"""Read-only service-provider and dynamic class-link audit of private QA candidate."""
import collections,hashlib,json,pathlib,re,struct,sys,zipfile
apk=pathlib.Path(sys.argv[1]); ev=pathlib.Path(sys.argv[2]);ev.mkdir(parents=True,exist_ok=True)
assert hashlib.sha256(apk.read_bytes()).hexdigest()=='b78bc694377347d683c28a71a8718054a57f057eb96f872ded029d3d2082001b'
prefix='hitel.kyobopair.ebook.'
def u32(d,p):return struct.unpack_from('<I',d,p)[0]
def u16(d,p):return struct.unpack_from('<H',d,p)[0]
def name(x):return x[1:-1].replace('/','.') if x.startswith('L') and x.endswith(';') else x
defs={}; dex_strings={}; svc={}; bad=[]
with zipfile.ZipFile(apk) as z:
    for fn in z.namelist():
        if not re.fullmatch(r'classes\d*\.dex',fn):continue
        d=z.read(fn)
        sn,so,tn,to,pn,po,fnn,fo,mn,mo,cn,co=struct.unpack_from('<12I',d,56)
        strings=[]
        for i in range(sn):
            p=u32(d,so+4*i)
            while d[p]&128:p+=1
            p+=1
            strings.append(d[p:d.index(b'\0',p)].replace(b'\xc0\x80',b'\0').decode('utf-8','surrogatepass'))
        types=[name(strings[u32(d,to+4*i)]) for i in range(tn)]
        for i in range(cn):
            c,flags,sup,interfaces,_,_,_,_=struct.unpack_from('<8I',d,co+32*i)
            parents=[] if sup==0xffffffff else [types[sup]]
            if interfaces:parents.extend(types[u16(d,interfaces+4+2*j)] for j in range(u32(d,interfaces)))
            assert types[c] not in defs
            defs[types[c]]={'parents':parents,'flags':flags,'dex':fn}
        dex_strings[fn]=set(strings)
    for n in z.namelist():
        if n.startswith('META-INF/services/') and not n.endswith('/'):
            interface=n[len('META-INF/services/'):]
            try:providers=[l.split('#',1)[0].strip() for l in z.read(n).decode('utf-8').splitlines()]
            except UnicodeError:bad.append(n);continue
            svc[interface]=[x for x in providers if x]
def subtype(a,b):
    seen=set(); todo=[a]; unknown=False
    while todo:
        x=todo.pop()
        if x==b:return 'yes'
        if x in seen:continue
        seen.add(x)
        if x not in defs:
            if x!='java.lang.Object':unknown=True
            continue
        todo.extend(defs[x]['parents'])
    return 'unknown_external_parent' if unknown else 'no'
rows=[]
for interface,providers in sorted(svc.items()):
    for provider in providers:
        rows.append({'interface':interface,'provider':provider,'interface_defined':interface in defs,'provider_defined':provider in defs,'assignable':subtype(provider,interface) if provider in defs else 'provider_missing','relocated_interface_exists':prefix+interface in defs,'relocated_provider_exists':prefix+provider in defs,'relocated_service_file_exists':prefix+interface in svc})
factory=[x for x in defs if 'DispatcherFactory' in x]
factory_interfaces=[x for x in factory if defs[x]['flags']&0x200]
implementors={x:[p for p,v in defs.items() if x in v['parents']] for x in factory_interfaces}
dynamic=[]
for d,strings in dex_strings.items():
    for x in sorted(strings):
        if x.startswith(('kotlinx.coroutines.','hitel.kyobopair.ebook.kotlinx.coroutines.')) and ('DispatcherFactory' in x or 'services/' in x):
            dynamic.append({'dex':d,'literal':x,'defined':x in defs,'relocated_defined':prefix+x in defs})
known_interfaces=[prefix+'kotlinx.coroutines.internal.q',prefix+'kotlinx.coroutines.I']
known_implementors={i:[{'name':n,**d} for n,d in defs.items() if n!=i and not d['flags']&0x600 and subtype(n,i)=='yes'] for i in known_interfaces}
assert all(i in defs and defs[i]['flags']&0x200 for i in known_interfaces)
report={'known_obfuscated_interfaces':known_interfaces,'known_concrete_implementors':known_implementors,'known_service_file_present':{i:i in svc for i in known_interfaces},'classes':len(defs),'service_file_count':len(svc),'unreadable_service_files':bad,'registrations':rows,'dispatcher_class_definitions':{x:defs[x] for x in factory},'direct_factory_implementors':implementors,'dispatcher_name_literals':dynamic,'limitations':['Class name strings are candidates, not proof of call sites.','Obfuscated interfaces may not contain DispatcherFactory in their names.','Missing registration alone is not proof when R8 optimizes service loading.','No runtime code executed.']}
assert len(defs)==55120
(ev/'service-link-audit.json').write_text(json.dumps(report,indent=2))
print('SERVICE_LINK_AUDIT',json.dumps(report),flush=True)
