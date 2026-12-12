"""Audit the JVM-reassembled APKs against the old modules. No Android device required."""
from pathlib import Path
import collections,hashlib,io,json,sys,zipfile,subprocess
from PIL import Image,ImageSequence
from build_lite import textfont,default,filehash
from lite_media import image_ext,special
from verify_apk import verify

def compare(a,b):
    if a==b:return
    old,new=[Image.open(io.BytesIO(raw)) for raw in (a,b)]
    assert old.size==new.size and old.format==new.format
    if old.format=='PNG':assert special(a)==special(b)
    assert getattr(old,'n_frames',1)==getattr(new,'n_frames',1)
    for x,y in zip(ImageSequence.Iterator(old),ImageSequence.Iterator(new)):
        r,g,blue,alpha=y.convert('RGBA').split()
        assert alpha.tobytes()==x.convert('RGBA').getchannel('A').tobytes()
        assert r.tobytes()==g.tobytes()==blue.tobytes()
        if old.format=='GIF':assert x.info['duration']==y.info['duration']

def audit(source,lite,work,bt):
    report=verify(lite,bt)
    report.update(source_sha256=filehash(source),bytes=lite.stat().st_size,original_bytes=source.stat().st_size,
                  scope='Signed outer APK and JVM reconstruction, excludes Android launch',modules={})
    with zipfile.ZipFile(source) as orig, zipfile.ZipFile(lite) as dst:
        assert dst.testzip() is None
        report['table_bytes']=dst.getinfo('resources.arsc').file_size
        report['old_table_bytes']=orig.getinfo('resources.arsc').file_size
        report['default_korean_font']=default
        for owner in ('millie','willa'):
            counts=collections.Counter()
            root='assets/modules/'+owner+'/'
            for row in dst.read(root+'parts.tsv').decode().splitlines():
                leaf,digest=row.split('\t')
                if root+leaf in dst.namelist():
                    blob=dst.read(root+leaf)
                    assert orig.read(root+leaf)==blob and hashlib.sha256(blob).hexdigest()==digest
                    counts['unchanged_parts']+=1
                    continue
                path=work/'restored'/owner/leaf
                assert filehash(path)==digest
                subprocess.run([bt/'apksigner','verify',path],check=True)
                counts['reassembled_parts']+=1
                with zipfile.ZipFile(io.BytesIO(orig.read(root+leaf))) as a,zipfile.ZipFile(path) as b:
                    assert b.testzip() is None
                    assert not any(n.startswith('lib/') and not n.startswith('lib/arm64-v8a/') for n in b.namelist())
                    for n in a.namelist():
                        if n.startswith('META-INF/') or n=='stamp-cert-sha256':continue
                        if n.startswith('lib/') and not n.startswith('lib/arm64-v8a/'):
                            counts['removed_non_arm64']+=1
                            continue
                        before,after=a.read(n),b.read(n)
                        if textfont(n):
                            assert after==dst.read(default)
                            counts['shared_korean_font_paths']+=1
                        elif n.lower().endswith(image_ext):
                            compare(before,after)
                            counts['images_checked']+=1
                            counts['images_changed']+=int(before!=after)
                        else:
                            assert before==after,n
                            counts['unchanged_other_files']+=1
                            if n.endswith(('.ttf','.otf')):counts['retained_special_fonts']+=1
            report['modules'][owner]=dict(counts)
        report['host_payloads_unchanged']=0
        for n in orig.namelist():
            if n in ['AndroidManifest.xml','resources.arsc','classes7.dex'] or n.startswith(('META-INF/','assets/modules/millie/','assets/modules/willa/')):continue
            if '/ks_millie_' in n or '/ks_welaaa_' in n:continue
            assert orig.read(n)==dst.read(n),n
            report['host_payloads_unchanged']+=1
    return report

if __name__=='__main__':print(json.dumps(audit(*map(Path,sys.argv[1:])),indent=2))
