"""Build a component/asset-preserving static packaging intermediate.
Keep required split declarations and original security settings. Do not claim runnable.
"""
import collections,copy,hashlib,json,os,pathlib,re,struct,sys,zipfile
from frameworks.base.tools.aapt2 import Resources_pb2 as pb
root=pathlib.Path(sys.argv[1])
res=root/'tv-resource-merged'
src=root/'tv-baseline-inputs'
out=root/'tv-package-intermediate'
out.mkdir(exist_ok=True)
maps=json.loads((root/'tv-kiwoom/link/class-address-map.json').read_text())
specs=[('tradingview','TradingView.apk',0x7f),('kiwoom_s','default.apk',0x80),('kiwoom_global','S.apk',0x81)]
ANDROID='http://schemas.android.com/apk/res/android'
def elements(e):
    return [n for n in e.child if n.HasField('element')]
def attrs(e):
    return {(a.namespace_uri,a.name):a for a in e.attribute}
def value(a):
    if a is None:return ''
    return a.value
def get(e,n,ns=ANDROID):
    return value(attrs(e).get((ns,n)))
def walk(e):
    yield e
    for n in elements(e):yield from walk(n.element)
def fq(name,pkg):
    if not name:return name
    return pkg+name if name.startswith('.') else pkg+'.'+name if '.' not in name else name
def relocated(name,pkg,mapping):
    name=fq(name,pkg)
    if not name:return name
    d='L'+name.replace('.','/')+';'
    return mapping.get(d,d)[1:-1].replace('/','.')
def rewrite_string(a,s):
    if a.value==s:return
    a.value=s
    if a.HasField('compiled_item'):
        item=a.compiled_item
        if item.HasField('str'):item.str.value=s
        elif item.HasField('raw_str'):item.raw_str.value=s
        else:raise ValueError('Unexpected compiled class/authority value: '+a.name)
def remap_ref(msg,shift):
    for field,v in msg.ListFields():
        if field.type!=field.TYPE_MESSAGE:continue
        if field.label==field.LABEL_REPEATED:
            for item in v:remap_ref(item,shift)
        else:remap_ref(v,shift)
    if msg.DESCRIPTOR.full_name=='aapt.pb.Reference' and msg.id>>24==0x7f:
        msg.id=(msg.id&0xffffff)|(shift<<24)
    if msg.DESCRIPTOR.full_name=='aapt.pb.XmlAttribute' and msg.resource_id>>24==0x7f:
        msg.resource_id=(msg.resource_id&0xffffff)|(shift<<24)
def clean_source(msg):
    for f,v in list(msg.ListFields()):
        if f.type!=f.TYPE_MESSAGE:continue
        if f.label==f.LABEL_REPEATED:
            for item in v:clean_source(item)
        else:clean_source(v)
    if msg.DESCRIPTOR.full_name=='aapt.pb.Source':msg.ClearField('path_idx')
component_tags={'activity','activity-alias','service','receiver','provider'}
component_attrs={'name','targetActivity','parentActivityName','backupAgent','appComponentFactory','manageSpaceActivity','zygotePreloadName'}
manifests=[]
stats=[]
for module,name,pkgid in specs:
    doc=pb.XmlNode.FromString((res/(module+'.original-manifest.pb')).read_bytes())
    e=doc.element
    package=get(e,'package','')
    mapping=maps.get(module,{})
    assert package
    clean_source(doc)
    remap_ref(doc,pkgid)
    apps=[n.element for n in elements(e) if n.element.name=='application']
    assert len(apps)==1
    app=apps[0]
    for node in walk(app):
        for a in node.attribute:
            if a.namespace_uri==ANDROID and a.name in component_attrs and (node.name in component_tags or node.name=='application'):
                rewrite_string(a,relocated(a.value,package,mapping))
    count=collections.Counter(n.element.name for n in elements(app))
    stats.append({'module':module,'package':package,'application':get(app,'name'),'components':{k:count[k] for k in sorted(component_tags)},'root_elements':dict(collections.Counter(n.element.name for n in elements(e)))})
    manifests.append((module,doc,app,package))
# Preserve each relocated source manifest before mutating the primary.
for mod,doc,_,_ in manifests:
    (out/(mod+'.relocated-manifest.pb')).write_bytes(doc.SerializeToString())
# Use primary root and app. All secondary application attributes are tracked, not silently overwritten.
module,main,app,package=manifests[0]
conflicts=[]
def record(kind,**fields):
    conflicts.append({'kind':kind,**fields})
def canonical_value(a):
    # Source position, lexical spelling and attribute order are not runtime semantics.
    if a.HasField('compiled_item'):
        item=type(a.compiled_item)()
        item.CopyFrom(a.compiled_item)
        clean_source(item)
        return ('typed',item.SerializeToString(deterministic=True))
    return ('raw',a.value)
def canonical_attribute(a):
    return (a.namespace_uri,a.name,a.resource_id,canonical_value(a))
def semantic(n):
    if not n.HasField('element'):
        return ('text',n.text)
    e=n.element
    return ('element',e.namespace_uri,e.name,
            tuple(sorted(canonical_attribute(a) for a in e.attribute)),
            tuple(semantic(child) for child in e.child))
def keyed(n):
    e=n.element
    tag=e.name
    key=get(e,'name')
    if tag=='uses-feature' and not key:key=get(e,'glEsVersion')
    if tag=='uses-sdk':key='sdk'
    if tag in ('queries','supports-screens','compatible-screens','uses-configuration'):return None
    return (tag,key) if key else None
def append_children(dest,source,scope,mod):
    existing={keyed(n):n for n in elements(dest) if keyed(n)}
    allbytes={semantic(n) for n in elements(dest)}
    for n in elements(source):
        if n.element.name=='application':continue
        key=keyed(n)
        sig=semantic(n)
        if sig in allbytes:continue
        if key and key in existing:
            record('manifest_element_conflict',module=mod,scope=scope,tag=key[0],name=key[1])
            continue
        dest.child.add().CopyFrom(n)
        if key:existing[key]=n
        allbytes.add(sig)
for mod,doc,secondary,oldpkg in manifests[1:]:
    for a in secondary.attribute:
        k=(a.namespace_uri,a.name)
        current=attrs(app).get(k)
        if current is None:
            # Global application attribute changes need explicit compatibility review.
            record('secondary_application_attribute',module=mod,name=a.name,value=a.value)
        elif canonical_attribute(current)!=canonical_attribute(a):
            record('application_attribute_conflict',module=mod,name=a.name,primary=current.value,secondary=a.value)
    for a in doc.element.attribute:
        k=(a.namespace_uri,a.name)
        current=attrs(main.element).get(k)
        if current is None or canonical_attribute(current)!=canonical_attribute(a):
            record('root_attribute_difference',module=mod,name=a.name,primary=value(current),secondary=a.value)
    append_children(main.element,doc.element,'root',mod)
    append_children(app,secondary,'application',mod)
# Preserve the original primary package and split requirements. This is not an installable final manifest.
# Every source manifest retained for subsequent resolution.
(out/'manifest-candidate.pb').write_bytes(main.SerializeToString())
providers=collections.defaultdict(list)
for node in elements(app):
    if node.element.name=='provider':
        for authority in get(node.element,'authorities').split(';'):
            if authority:providers[authority].append(get(node.element,'name'))
for auth,names in providers.items():
    if len(names)>1:record('provider_authority_collision',authority=auth,components=names)
# Check actual component classes against every compiled DEX; no class is fabricated.
def dex_descriptors(data):
    def u32(p):return struct.unpack_from('<I',data,p)[0]
    def string(i):
        pos=u32(u32(60)+i*4)
        while data[pos]&0x80:pos+=1
        pos+=1
        return data[pos:data.index(b'\0',pos)].decode('utf-8','surrogatepass')
    assert data[:4]==b'dex\n'
    types_off=u32(68)
    classes=u32(96)
    classes_off=u32(100)
    return {string(u32(types_off+u32(classes_off+i*32)*4)) for i in range(classes)}
compiled_classes=set()
for p in sorted((root/'tv-kiwoom/link/combined-dex').glob('classes*.dex')):
    compiled_classes.update(dex_descriptors(p.read_bytes()))
assert len(compiled_classes)==132125
component_resolution=collections.Counter()
for node in elements(app):
    if node.element.name not in component_tags:continue
    name=get(node.element,'name')
    if not name:record('component_name_missing',tag=node.element.name);continue
    descriptor='L'+name.replace('.','/')+';'
    if descriptor in compiled_classes:
        component_resolution['in_compiled_dex']+=1
    elif name.startswith('android.'):
        component_resolution['platform_class_requires_runtime_check']+=1
    else:
        component_resolution['missing']+=1
        record('component_class_missing',tag=node.element.name,name=name)
counts=collections.Counter(n.element.name for n in elements(app))
expected=sum(sum(s['components'].values()) for s in stats)
actual=sum(counts[k] for k in component_tags)
assets={}
asset_count=0
with zipfile.ZipFile(out/'assets-native.zip','w',zipfile.ZIP_DEFLATED) as target:
    for mod,name,_ in specs:
        with zipfile.ZipFile(src/name) as z:
            for i in z.infolist():
                if i.is_dir() or not i.filename.startswith(('assets/','lib/')):continue
                path=i.filename
                raw=z.read(i)
                digest=hashlib.sha256(raw).hexdigest()
                asset_count+=1
                if path in assets:
                    if assets[path]['sha256']==digest:continue
                    # Preserve all bytes; relocating a path does not prove original call sites resolve.
                    new=path.split('/')[0]+'/__module_'+mod+'/'+path.split('/',1)[1]
                    record('asset_path_conflict',module=mod,path=path,candidate_path=new)
                    path=new
                assert path not in assets,path
                assets[path]={'module':mod,'sha256':digest}
                target.writestr(path,raw)
summary={'modules':stats,'component_count_original':expected,'component_count_candidate':actual,
         'candidate_components':{k:counts[k] for k in sorted(component_tags)},'component_resolution':dict(component_resolution),
         'asset_native_files_original':asset_count,'asset_native_files_preserved':len(assets),
         'unresolved':len(conflicts),'conflict_kinds':dict(collections.Counter(x['kind'] for x in conflicts)),
         'primary_application':get(app,'name'),'runtime_ready':False,'apk_built':False}
(out/'report.json').write_text(json.dumps({'summary':summary,'conflicts':conflicts,'asset_index':assets},indent=2))
print('MANIFEST_ASSET_CANDIDATE',json.dumps(summary),flush=True)
for row in conflicts:print('MANIFEST_ASSET_CONFLICT',json.dumps(row),flush=True)
