"""Read-only manifest component and native dependency inventory.
Does not execute native libraries, modify protections, or infer access authorization.
"""
import collections,json,pathlib,re,subprocess,sys,tempfile,zipfile
apk=pathlib.Path(sys.argv[1]);bt=pathlib.Path(sys.argv[2]);ev=pathlib.Path(sys.argv[3]);ev.mkdir(parents=True,exist_ok=True)
def run(*args):
    return subprocess.run(list(map(str,args)),capture_output=True,text=True,check=True).stdout
manifest=run(bt/'aapt2','dump','xmltree','--file','AndroidManifest.xml',apk)
components=[];current=None;node_indent=-1
for l in manifest.splitlines():
    m=re.match(r'^(\s*)E:\s+([\w.-]+)',l)
    if m:
        node_indent=len(m[1]);current=None
        if m[2] in ('application','activity','activity-alias','service','provider','receiver','instrumentation'):
            current={'type':m[2]};components.append(current)
        continue
    m=re.match(r'^\s*A:\s+.*?:(name|process|targetActivity|authorities|exported|permission|appComponentFactory)(?:\([^)]*\))?=(.*)$',l)
    if current is not None and m:current[m[1]]=m[2]
authorities=collections.defaultdict(list)
for x in components:
    if x['type']=='provider':
        for a in x.get('authorities','').strip('"').split(';'):
            if a:authorities[a].append(x.get('name'))
native=[]
with zipfile.ZipFile(apk) as z,tempfile.TemporaryDirectory() as td:
    for n in z.namelist():
        if not re.fullmatch(r'lib/[^/]+/[^/]+\.so',n):continue
        p=pathlib.Path(td)/'lib.so';p.write_bytes(z.read(n))
        header=run('readelf','-h',p);dynamic=run('readelf','-d',p);symbols=run('readelf','--dyn-syms','--wide',p)
        native.append({'path':n,'abi':n.split('/')[1],'machine':re.findall(r'Machine:\s*(.*)',header),'needed':re.findall(r'\(NEEDED\).*?\[(.*?)\]',dynamic),'soname':re.findall(r'\(SONAME\).*?\[(.*?)\]',dynamic),'jni_export_count':len(re.findall(r'\bJava_[\w$]+',symbols)),'jni_onload':bool(re.search(r'\bJNI_OnLoad\b',symbols))})
byabi=collections.defaultdict(set)
for x in native:
    byabi[x['abi']].add(x['path'].rsplit('/',1)[1]);byabi[x['abi']].update(x['soname'])
for x in native:x['not_packaged_dependencies']=[n for n in x['needed'] if n not in byabi[x['abi']]]
report={'manifest_component_count':len(components),'manifest_types':dict(collections.Counter(x['type'] for x in components)),'duplicate_authority_candidates':{k:v for k,v in authorities.items() if len(v)>1},'native_libraries':native,'limitations':['Unpackaged libraries may be Android platform libraries; this is not a missing-library verdict.','Manifest attributes are inventory only, not a full class or permission gate.','JNI dynamic registration and initialization order require separate checks.']}
(ev/'manifest-native-audit.json').write_text(json.dumps(report,indent=2))
print('MANIFEST_NATIVE_INVENTORY',json.dumps(report),flush=True)
