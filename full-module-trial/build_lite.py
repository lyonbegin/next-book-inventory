"""Package a lean version of a verified four-app APK, preserving mapped and original resource IDs."""
import argparse,collections,copy,hashlib,io,json,re,shutil,struct,subprocess,sys,zipfile
from pathlib import Path
from guest_manifest import parse
from verify_apk import verify
from merge_pool import Table,U16,U32,W,chunks,Pool,encode
import lite_media

def sha(data):
    return hashlib.sha256(data).hexdigest()

def filehash(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def manifest26(raw):
    # Android 8+ can read sparse configuration offsets.
    parts,strings,_,_,_=parse(raw)
    data=bytearray(raw)
    off=8
    edits=0
    for kind,x in parts:
        if kind==0x102 and strings[U32(x,20)]=='uses-sdk':
            start,stride,count=struct.unpack_from('<HHH',x,24)
            for j in range(count):
                p=16+start+stride*j
                if strings[U32(x,p+4)]=='minSdkVersion':
                    assert x[p+15]==16 and U32(x,p+16)==24
                    W(data,off+p+16,26)
                    edits+=1
        off+=len(x)
    assert edits==1
    return bytes(data)

def sparse(raw,aliases):
    original=Table(raw)
    roots=list(chunks(raw,12,len(raw)))
    strings=Pool(roots[0][1])
    for i,n in enumerate(strings.names):
        if n in aliases:
            strings.raw[i]=encode(aliases[n],strings.utf8)
            strings.names[i]=aliases[n]
    pkg=roots[1][1];body=bytearray(pkg[:288])
    for kind,x in chunks(pkg,288,len(pkg)):
        if kind==0x201:
            h=U16(x,2);data=U32(x,16)
            assert x[9]==0
            entries=[(i,offset) for i,(offset,) in enumerate(struct.iter_unpack('<I',x[h:data])) if offset!=0xffffffff]
            if entries and len(entries)<U32(x,12) and all(i<=65535 and offset%4==0 and offset//4<=65535 for i,offset in entries):
                buf=bytearray(x[:h])
                buf[9]=1
                W(buf,12,len(entries))
                buf+=b''.join(struct.pack('<HH',i,offset//4) for i,offset in entries)
                W(buf,16,len(buf));buf+=x[data:];W(buf,4,len(buf))
                x=buf
        body+=x
    W(body,4,len(body))
    data=bytearray(raw[:12])+strings.build()+body
    W(data,4,len(data))
    check=Table(bytes(data))
    assert check.entries==original.entries and check.spec==original.spec
    assert check.global_pool.names==strings.names and check.config.keys()==original.config.keys()
    for k in check.config:assert check.config[k][1]==original.config[k][1]
    return bytes(data)

def textfont(n):
    # Match Korean book/UI families only. Leave icon, PDF signature and numeric fonts alone.
    return (n.startswith('assets/fonts/') and n.lower().endswith(('.ttf','.otf'))) or n in {
        'res/font/pretendard_regular.otf','res/font/pretendard_bold.otf','res/font/pretendard_semibold.otf',
        'res/font/kopub_batang_light_subset.ttf','res/9Vf.otf','res/VjA.ttf','res/n18.otf','res/t8Q.otf'}

sig=re.compile(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',re.I)
default='res/font/pretendard_regular.otf'

def shell(*args):
    subprocess.run(list(map(str,args)),check=True,stdout=subprocess.DEVNULL)

def sign(raw,dst):
    aligned=raw.with_suffix('.aligned')
    shell(bt/'zipalign','-f','-P','16','4',raw,aligned)
    shell(bt/'apksigner','sign','--ks',work/'debug.jks','--ks-pass','pass:android','--v4-signing-enabled','false','--out',dst,aligned)
    shell(bt/'apksigner','verify',dst)
    shell(bt/'zipalign','-c','-P','16','4',dst)
    aligned.unlink()

def segments(path,out,key,links):
    # Copy only non-shared byte intervals. Reassembly also retains ZIP alignment and signatures.
    start=0;index=[]
    with zipfile.ZipFile(path) as z,path.open('rb') as src,out.open(key+'.bin','w',force_zip64=False) as payload:
        for e in sorted(z.infolist(),key=lambda i:i.header_offset):
            if e.filename not in links:continue
            assert e.compress_type==0
            src.seek(e.header_offset)
            offset=e.header_offset+30+sum(struct.unpack_from('<HH',src.read(30),26))
            assert offset>=start
            src.seek(start)
            payload.write(src.read(offset-start))
            index.append(str(offset-start)+'\t'+links[e.filename]+'\n')
            start=offset+e.file_size
        src.seek(start)
        shutil.copyfileobj(src,payload)
        index.append(str(path.stat().st_size-start)+'\t\n')
    out.writestr(key+'.idx',''.join(index))

def package_part(z,owner,name,key,out,sources,stats):
    file=cache/(owner+'-'+name)
    raw=file.with_suffix('.unsigned')
    links={}
    with zipfile.ZipFile(io.BytesIO(z.read(key))) as src,zipfile.ZipFile(raw,'w') as result:
        for e in src.infolist():
            n=e.filename
            if sig.match(n) or n=='stamp-cert-sha256':continue
            if n.startswith('lib/') and not n.startswith('lib/arm64-v8a/'):
                stats['non_arm64_files_removed']+=1
                continue
            b=src.read(e)
            if n.startswith(('res/','assets/')) and textfont(n):
                b=z.read(default);links[n]=default
                stats['korean_font_paths_redirected']+=1
            elif n.startswith('res/') and b and sha(b) in sources:
                dest=sources[sha(b)]
                if n.lower().endswith(lite_media.image_ext):
                    b=(cache/'media'/sha(b)).read_bytes()
                links[n]=dest
            elif n.startswith('assets/') and b and n.lower().endswith(lite_media.image_ext):
                b=lite_media.transform(b)
            result.writestr(n,b,compress_type=0 if n in links else e.compress_type)
    sign(raw,file)
    raw.unlink()
    with zipfile.ZipFile(file) as test,zipfile.ZipFile(io.BytesIO(z.read(key))) as src:
        assert test.testzip() is None
        for n in src.namelist():
            if n.endswith(('.dex','.so','.db','.jet','.arsc')) or n=='AndroidManifest.xml':
                if n.startswith('lib/') and not n.startswith('lib/arm64-v8a/'):continue
                assert test.read(n)==src.read(n),n
        for n in links:
            if n.lower().endswith(lite_media.image_ext) and test.read(n)!=src.read(n):
                stats['updated_rasters']+=1
    stats['shared_paths']+=len(links)
    segments(file,out,key,links)
    return filehash(file)

def build():
    adapters={'assets/reader-bootstrap/'+name+'.dex':(work/(name+'.dex')).read_bytes()
              for name in ('millie','willa')}
    lite_media.run(a.source,cache/'media')
    stats={o:collections.Counter() for o in ('millie','willa')}
    aliases={};sources={};modified={}
    raw=cache/'lite-unsigned.apk'
    with zipfile.ZipFile(a.source) as z,zipfile.ZipFile(raw,'w',compression=8,compresslevel=7) as out:
        for e in z.infolist():
            n=e.filename
            if not n.startswith('res/') or not ('/ks_millie_' in n or '/ks_welaaa_' in n):continue
            b=z.read(n);h=sha(b)
            if not b:continue
            leaf=Path(n).name
            unprefixed=n.replace('ks_millie_','').replace('ks_welaaa_','')
            if textfont(unprefixed):
                aliases[n]=default
                continue
            if h in sources and not n.endswith('.xml'):
                aliases[n]=sources[h]
                continue
            sources[h]=n
            if n.lower().endswith(lite_media.image_ext):
                modified[n]=(cache/'media'/h).read_bytes()
        for path,data in adapters.items():out.writestr(path,data)
        for e in z.infolist():
            n=e.filename
            if n in adapters:continue
            if n in aliases or sig.match(n) or n.startswith(('assets/modules/willa/','assets/modules/millie/')):continue
            if n=='AndroidManifest.xml':b=manifest26(z.read(e))
            elif n=='classes7.dex':b=(work/'dex/classes.dex').read_bytes()
            elif n=='resources.arsc':b=sparse(z.read(e),aliases)
            elif n in modified:b=modified[n]
            else:b=z.read(e)
            out.writestr(copy.copy(e),b)
        for owner,st in stats.items():
            root='assets/modules/'+owner+'/'
            rows=[]
            for row in z.read(root+'parts.tsv').decode().splitlines():
                name,old=row.split('\t')
                key=root+name
                if name in ('base.apk','config.mdpi.apk'):
                    new=package_part(z,owner,name,key,out,sources,st)
                else:
                    b=z.read(key);assert sha(b)==old
                    out.writestr(key,b)
                    new=old
                rows.append(name+'\t'+new+'\n')
                print(owner,name,new,flush=True)
            out.writestr(root+'parts.tsv',''.join(rows))
    sign(raw,a.output)
    audit=verify(a.output,bt)
    with zipfile.ZipFile(a.source) as old, zipfile.ZipFile(a.output) as z:
        assert z.testzip() is None
        for path,data in adapters.items():assert z.read(path)==data
        for n in old.namelist():
            if n in adapters:continue
            if n.startswith(('assets/modules/millie/','assets/modules/willa/')) or n in aliases or n in modified or sig.match(n):continue
            if n in ('AndroidManifest.xml','classes7.dex','resources.arsc'):continue
            assert old.read(n)==z.read(n),n
        for k in ('resources','badging'):
            proc=subprocess.run([bt/'aapt2','dump',k,a.output],capture_output=True,check=True)
            if proc.stderr:raise ValueError(proc.stderr[:512])
            if k=='resources':assert b'ks_millie_exo_icon_fastforward' in proc.stdout
            else:assert b'testmungo.mok.android.ui.activity.intro.IntroActivity' in proc.stdout
        audit.update(source_sha256=filehash(a.source),original_bytes=a.source.stat().st_size,bytes=a.output.stat().st_size,
          table_bytes=z.getinfo('resources.arsc').file_size,shared_resource_aliases=len(aliases),modules=stats,
          shared_font=default,min_sdk=26,guest_switch_min_sdk=30,mode='static and signature checks')
    (cache/'lite-report.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(audit)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for field in ('source','output','work','cache','bt'):p.add_argument('--'+field,type=Path,required=True)
    a=p.parse_args()
    cache=a.cache;work=a.work;bt=a.bt
    build()
