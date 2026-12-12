"""Build a local signed ARM64 trial. Requires aapt2, D8, JDK and apksigner. ECJ is optional."""
import argparse,os,sys,subprocess,zipfile,hashlib,shutil,json,re,copy
from pathlib import Path
from guest_manifest import merge
from verify_apk import verify
from pool_check import pool,ROOT
def align_min_sdk(manifest, module_manifests, requested):
    # Derive the actual installation floor from every declared module requirement.
    import struct
    from manifest_tools import parse, U32, NIL
    def read(raw):
        nodes=parse(raw)[-1]
        entries=[(pos,attrs) for pos,t,tag,attrs in nodes if t==0x102 and tag=='uses-sdk']
        if len(entries)!=1: raise ValueError('Expected exactly one uses-sdk node')
        pos,attrs=entries[0]
        value=attrs.get('minSdkVersion')
        if not isinstance(value,tuple) or value[0] not in (16,17):
            raise ValueError(('Unsupported minSdkVersion',value))
        return pos,value[1]
    host_pos,host_min=read(manifest)
    floors={'host':host_min,**{owner:read(raw)[1] for owner,raw in module_manifests.items()}}
    floor=max(requested,*floors.values())
    chunks,strings,_,_,before=parse(manifest)
    node=bytearray(chunks[host_pos][1])
    start,stride,count=struct.unpack_from('<HHH',node,24)
    matches=0
    for i in range(count):
        off=16+start+i*stride
        if strings[U32(node,off+4)]=='minSdkVersion':
            struct.pack_into('<I',node,off+8,NIL)
            node[off+15]=16
            struct.pack_into('<I',node,off+16,floor)
            matches+=1
    if matches!=1: raise ValueError('Could not update minSdkVersion')
    body=b''.join(bytes(node) if i==host_pos else raw for i,(_,raw) in enumerate(chunks))
    result=struct.pack('<HHI',3,8,len(body)+8)+body
    expected=[(t,tag,dict(attrs,minSdkVersion=(16,floor)) if pos==host_pos else attrs) for pos,t,tag,attrs in before]
    actual=[(t,tag,attrs) for _,t,tag,attrs in parse(result)[-1]]
    if actual!=expected or read(result)[1]!=floor: raise ValueError('SDK patch changed unexpected manifest nodes')
    return result,floor,floors

p=argparse.ArgumentParser()
for k in ['host','millie','willa','bt','sdk','work','output']:p.add_argument('--'+k,type=Path,required=True)
p.add_argument('--ecj',type=Path,required=False)
p.add_argument('--reuse-pool',action='store_true')
p.add_argument('--bridge-only',action='store_true')
p.add_argument('--min-api',type=int,default=29)
a=p.parse_args()
def run(*args):
    subprocess.run(list(map(str,args)),check=True)
def digest(f):
    with open(f,'rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
w=a.work;bt=a.bt
for folder in ('classes','dex','src','parts','store'):(w/folder).mkdir(parents=True,exist_ok=True)
if not a.reuse_pool:pool(a.host,a.millie,a.willa,w,bt/'aapt2')
check=json.loads((w/'verified.json').read_text())
assert check['host_sha256']==digest(a.host)
with zipfile.ZipFile(a.host) as host:
    store=w/'store/base.apk'
    store.write_bytes(host.read('assets/modules/store/base.apk'))
    with zipfile.ZipFile(store) as z:(w/'store/store-manifest.xml').write_bytes(z.read('AndroidManifest.xml'))
    (w/'store/pool-report.json').write_text(json.dumps({'probe_id':'0x7f13507f'}))
    module_manifests={o:(w/o/'store-manifest.xml').read_bytes() for o in ['millie','willa']}
    module_manifests['store']=(w/'store/store-manifest.xml').read_bytes()
    manifest,report=merge(host.read('AndroidManifest.xml'),{o:module_manifests[o] for o in ['millie','willa']})
    manifest,a.min_api,floors=align_min_sdk(manifest,module_manifests,a.min_api)
    report['sdk_floor']={'declared_minimums':floors,'final_min_sdk':a.min_api}
    print('SDK_FLOOR',json.dumps(report['sdk_floor'],sort_keys=True),flush=True)
os.environ['PYTHONPATH']=str(ROOT/'activity-all-trial')
run(sys.executable,ROOT/'ebook-host-trial/generate_registry.py',store,w/'src',w/'registry.json')
run(sys.executable,ROOT/'unified-resource-trial/src/generate_pool_metadata.py',w/'store',w/'src')
from guest_pool import bindings,rebuild
bindings(w)
sources=[ROOT/'startup-init-trial'/(n+'.java') for n in ['ModuleLoader','ModuleFiles','ModuleContext']]
sources+=[ROOT/'unified-resource-trial/src/ModuleResources.java',ROOT/'unified-resource-trial/floating/StartupTrialBridge.java']
sources+=list((w/'src').glob('*.java'))+[ROOT/'full-module-trial'/(n+'.java') for n in ['ModuleActivityFactory','GuestRuntime','SharedParts','FloatingSwitchMenu','GuestStartupService','FourStartupGate','GuestResourceContext','GuestBootstrapApplication']]
if a.ecj:
    run('java','-jar',a.ecj,'-proc:none','-1.8','-encoding','UTF-8','-classpath',a.sdk,'-d',w/'classes',*sources)
else:
    print('JAVA_COMPILER_LOCAL_JDK',flush=True)
    run('javac','-proc:none','-source','8','-target','8','-encoding','UTF-8','-classpath',a.sdk,'-d',w/'classes',*sources)
with zipfile.ZipFile(w/'bridge.jar','w') as jar:
    for path in (w/'classes').rglob('*.class'):jar.write(path,path.relative_to(w/'classes'))
run(bt/'d8','--lib',a.sdk,'--min-api',str(a.min_api),'--output',w/'dex',w/'bridge.jar')
assert len(list((w/'dex').glob('*.dex')))==1
if a.bridge_only:sys.exit(0)
modules={'millie':[],'willa':[('base.apk',a.willa)]}
with zipfile.ZipFile(a.millie) as z:
    for e in sorted(z.infolist(),key=lambda item:item.filename):
        if not e.filename.endswith('.apk'):continue
        dst=w/'parts'/Path(e.filename).name
        with z.open(e) as src,dst.open('wb') as out:shutil.copyfileobj(src,out)
        with zipfile.ZipFile(dst) as part:
            if 'classes.dex' in part.namelist():modules['millie'].insert(0,('base.apk',dst))
            else:modules['millie'].append((dst.name,dst))
# Diagnostic only. Leave the publisher's Millie base and all split archives byte-identical.
# Resource mappings in the host are unchanged. This is an attachment test only.
rebuild(w,{'willa':modules['willa']},bt)
assert len(modules['millie'])==4
sig=re.compile(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',re.I)
with zipfile.ZipFile(a.host) as host,zipfile.ZipFile(w/'unsigned.apk','w') as out:
    for e in host.infolist():
        n=e.filename
        if sig.match(n):continue
        if n=='AndroidManifest.xml':data=manifest
        elif n=='classes7.dex':data=(w/'dex/classes.dex').read_bytes()
        elif n=='resources.arsc':data=(w/'willa/resources.arsc').read_bytes()
        else:data=host.read(n)
        out.writestr(copy.copy(e),data)
    # Millie uses the installed APK loader shared with Store. Never replace a host library.
    from millie_native import install_libraries
    native_manifest=install_libraries(host,out,modules['millie'])
    for owner,parts in modules.items():
        with zipfile.ZipFile(w/owner/'store-res.zip') as resources:
            for e in resources.infolist():out.writestr(copy.copy(e),resources.read(e))
        root='assets/modules/'+owner+'/'
        rows=[]
        for name,f in parts:
            rows.append(name+'\t'+digest(f)+'\n')
            out.write(f,root+name,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
        out.writestr(root+'parts.tsv',''.join(rows))
        report[owner]['parts']=len(rows)
run(bt/'zipalign','-P','16','-f','4',w/'unsigned.apk',w/'aligned.apk')
if not (w/'debug.jks').exists():
    run('keytool','-genkeypair','-keystore',w/'debug.jks','-storepass','android','-keypass','android','-alias','debug','-dname','CN=Reader Trial','-keyalg','RSA','-keysize','2048','-validity','3650')
run(bt/'apksigner','sign','--ks',w/'debug.jks','--ks-pass','pass:android','--v4-signing-enabled','false','--out',a.output,w/'aligned.apk')
run(bt/'apksigner','verify','--verbose',a.output)
with zipfile.ZipFile(a.output) as z,zipfile.ZipFile(a.host) as host:
    assert len(z.namelist())==len(set(z.namelist())) and z.testzip() is None
    for name in host.namelist():
        if not sig.match(name) and name not in ['classes7.dex','resources.arsc','AndroidManifest.xml']:assert z.read(name)==host.read(name),name
    for owner,parts in modules.items():
        for name,path in parts:
            with z.open('assets/modules/'+owner+'/'+name) as f:assert hashlib.file_digest(f,'sha256').hexdigest()==digest(path)
    with zipfile.ZipFile(a.millie) as original:
        for name,path in modules['millie']:
            assert original.read(name)==z.read("assets/modules/millie/"+name)
            print("EMBEDDED_EXACT_STOCK",name,digest(path),flush=True)
    import io
    with zipfile.ZipFile(io.BytesIO(z.read('assets/modules/millie/base.apk'))) as packed:
        first=hashlib.sha256(packed.read('classes.dex')).hexdigest()
        if first!='dd2634b6d3cb3ec59c9d03182fe47f518b284ae77cd7fc5e49bf89c24be397aa':
            raise ValueError('Millie startup DEX differs from verified 5.47.3.0 original')
        print('SIGNED_MILLIE_STARTUP_DEX_MATCH',first,flush=True)
    for location,want in native_manifest.items():
        assert hashlib.sha256(z.read(location)).hexdigest()==want,location
    print("MILLIE_SIGNED_NATIVE_VERIFIED",len(native_manifest),flush=True)
    assert z.read('resources.arsc')==(w/'willa/resources.arsc').read_bytes()
xml=subprocess.check_output([bt/'aapt2','dump','xmltree','--file','AndroidManifest.xml',a.output],text=True)
assert sum('android.intent.category.LAUNCHER' in line for line in xml.splitlines())==1
for n in ['MainTabActivity','youngkangapp.scene.activity.MainActivity','MainV3Activity','testmungo.mok.android.ui.activity.main.MainActivity']:assert n in xml,n
from manifest_tools import parse
with zipfile.ZipFile(a.output) as signed:
    signed_sdk=[attrs.get('minSdkVersion') for _,t,tag,attrs in parse(signed.read('AndroidManifest.xml'))[-1] if t==0x102 and tag=='uses-sdk']
sdk_lines=[line.strip() for line in xml.splitlines() if 'minSdkVersion' in line]
print('SIGNED_MANIFEST_MIN_SDK',signed_sdk,'AAPT2_XML',sdk_lines,flush=True)
if signed_sdk!=[(16,a.min_api)]:
    raise ValueError(('Signed binary manifest minSdk mismatch',signed_sdk,a.min_api))
if len(sdk_lines)!=1:
    raise ValueError(('Expected exactly one AAPT2 SDK attribute',sdk_lines))
value=re.search(r'=\s*(?:\(type 0x10\)\s*)?(0x[0-9a-fA-F]+|\d+)\s*$',sdk_lines[0])
if not value or int(value[1],0)!=a.min_api:
    raise ValueError(('AAPT2 minSdk mismatch',sdk_lines,a.min_api))
audit=verify(a.output,bt)
audit['min_sdk']=a.min_api
assert audit['target']==check['new']
(w/'signed-qa.json').write_text(json.dumps(audit,indent=2)+'\n')
report.update(resources=check,sha256=audit['sha256'],size=a.output.stat().st_size,verification='static only; no runtime verdict')
(w/'trial-report.json').write_text(json.dumps(report,indent=2)+'\n')
print(report)
