"""Rebuild only the bridge and manifest of the original signed four-reader trial."""
import hashlib,os,re,shutil,subprocess,sys,tempfile,zipfile,copy
from pathlib import Path
from reader_adapters import compile_adapters, verify_base
from guest_manifest import parse,separate_reader_tasks
root=Path(__file__).resolve().parents[1]
apk,out,android,bt,keystore=map(lambda p:Path(p).resolve(),sys.argv[1:])
def run(*cmd):subprocess.run(list(map(str,cmd)),check=True)
def digest(f):return hashlib.file_digest(f,'sha256').hexdigest()
with apk.open('rb') as f:
    if digest(f)!='b0e97318b9e8d5e9ae6dd67f2066fbc931eda93153ed673216f97cbee8261d17':
        raise ValueError('Expected original signed 503515312-byte trial')
if out.exists():raise FileExistsError(out)
os.environ['PYTHONPATH']=str(root/'activity-all-trial')
sig=re.compile('^META-INF/(?:MANIFEST[.]MF|[^/]+[.](?:SF|RSA|DSA|EC))$',re.I)
with tempfile.TemporaryDirectory() as tmp,zipfile.ZipFile(apk) as src:
    w=Path(tmp)
    for folder in ['classes','dex','src']:(w/folder).mkdir()
    store=w/'base.apk'
    store.write_bytes(src.read('assets/modules/store/base.apk'))
    with zipfile.ZipFile(store) as z:(w/'store-manifest.xml').write_bytes(z.read('AndroidManifest.xml'))
    (w/'pool-report.json').write_text('{"probe_id":"0x7f13507f"}')
    run(sys.executable,root/'ebook-host-trial/generate_registry.py',store,w/'src',w/'registry')
    run(sys.executable,root/'unified-resource-trial/src/generate_pool_metadata.py',w,w/'src')
    sources=[root/'startup-init-trial'/(n+'.java') for n in ['ModuleLoader','ModuleFiles','ModuleContext']]
    sources+=[root/'unified-resource-trial/src/ModuleResources.java',root/'unified-resource-trial/floating/StartupTrialBridge.java']
    sources+=list((w/'src').glob('*.java'))+[root/'full-module-trial'/(n+'.java') for n in ['ModuleActivityFactory','GuestRuntime','SharedParts','FloatingSwitchMenu']]
    run('javac','-proc:none','-source','8','-target','8','-encoding','UTF-8','-bootclasspath',str(bt/'core-lambda-stubs.jar')+os.pathsep+str(android),'-d',w/'classes',*sources)
    run('jar','cf',w/'bridge.jar','-C',w/'classes','.')
    run(bt/'d8','--lib',android,'--min-api','24','--output',w/'dex',w/'bridge.jar')
    assert len(list((w/'dex').glob('*.dex')))==1
    for owner in ('millie','willa'):
        with src.open('assets/modules/'+owner+'/base.apk') as stream:verify_base(owner,stream)
    adapters=compile_adapters(android,bt,w/'bridge.jar')
    raw=src.read('AndroidManifest.xml')
    new=separate_reader_tasks(raw)
    assert separate_reader_tasks(new)==new
    counts={':millie':0,':willa':0}
    for before,after in zip(parse(raw)[-1],parse(new)[-1],strict=True):
        assert before[:3]==after[:3]
        a=before[-1].copy()
        proc=a.get('process')
        if before[2]=='activity' and proc in counts and 'taskAffinity' not in a:
            a['taskAffinity']='com.kyobo.ebook.common.b2c.reader.'+proc[1:]
            counts[proc]+=1
        assert a==after[-1]
    print('Separate activities',counts,flush=True)
    assert all(counts.values())
    edits={'AndroidManifest.xml':new,'classes7.dex':(w/'dex/classes.dex').read_bytes()}
    with zipfile.ZipFile(w/'unsigned.apk','w') as dst:
        for key,data in adapters.items():dst.writestr(key,data)
        for entry in src.infolist():
            n=entry.filename
            if sig.match(n):continue
            e=copy.copy(entry)
            e.extra=b''
            if n in edits:dst.writestr(e,edits[n])
            else:
                e._compresslevel=1
                with src.open(entry) as f,dst.open(e,'w') as g:shutil.copyfileobj(f,g,1024*1024)
    run(bt/'zipalign','-P','16','-f','4',w/'unsigned.apk',w/'aligned.apk')
    run(bt/'apksigner','sign','--ks',keystore,'--ks-pass','env:READER_KS_PASSWORD','--v4-signing-enabled','false','--out',w/'signed.apk',w/'aligned.apk')
    run(bt/'apksigner','verify','--verbose',w/'signed.apk')
    run(bt/'zipalign','-c','-P','16','4',w/'signed.apk')
    with zipfile.ZipFile(w/'signed.apk') as final:
        assert len(final.namelist())==len(set(final.namelist()))
        for key,data in adapters.items():assert final.read(key)==data
        for n in src.namelist():
            if sig.match(n):continue
            if n in edits:assert final.read(n)==edits[n]
            else:
                with src.open(n) as a,final.open(n) as b:assert digest(a)==digest(b),n
        print('Verified ZIP payloads',len(final.namelist()))
    shutil.copyfile(w/'signed.apk',out)
