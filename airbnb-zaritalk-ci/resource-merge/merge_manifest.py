"""Build a conservative merged manifest XML candidate with an explicit conflict gate.
No original security settings, signature permissions, or split requirements are disabled.
The candidate is inspection-only until all application/manifest conflicts are resolved.
"""
import sys,pathlib,json,copy,re,collections,xml.etree.ElementTree as ET
root=pathlib.Path(sys.argv[1])
A='{http://schemas.android.com/apk/res/android}'
ET.register_namespace('android','http://schemas.android.com/apk/res/android')
mapping=json.loads((root/'link/class-address-map.json').read_text())
names={k[1:-1].replace('/','.'):v[1:-1].replace('/','.') for k,v in mapping.items()}
def parse(mod):
    p=root/(mod+'-decoded')/'AndroidManifest.xml'
    return ET.parse(p).getroot()
a,z=map(parse,('airbnb','zaritalk'))
ap,zp=a.get('package'),z.get('package')
assert (ap,zp)==('com.airbnb.android','com.callbus.zaritalk')
# Work on copies. Preserve original names and permission/authority strings.
def qual(pkg,n):
    return pkg+n if n.startswith('.') else pkg+'.'+n if '.' not in n else n
classattrs={A+x for x in ('name','targetActivity','parentActivityName','backupAgent','appComponentFactory','manageSpaceActivity','zygotePreloadName','classLoader')}
class_tags={'application','activity','activity-alias','service','receiver','provider','instrumentation'}
def normalized(node,pkg,relocate):
    n=copy.deepcopy(node)
    for e in n.iter():
        if e.tag in class_tags:
            for attr in classattrs:
                if attr in e.attrib:
                    v=qual(pkg,e.attrib[attr])
                    e.set(attr,names.get(v,v) if relocate else v)
        if relocate:
            for k,v in list(e.attrib.items()):
                # Symbolic app-local resource names need an explicit second package.
                if re.fullmatch(r'[@?](?:\*)?[a-zA-Z0-9_]+/[A-Za-z0-9_.$]+',v):
                    prefix=v[0]; rest=v[1:]
                    if rest.startswith('*'):prefix+='*';rest=rest[1:]
                    e.set(k,prefix+pkg+':'+rest)
                elif re.fullmatch(r'[@?]0x7f[0-9a-fA-F]{6}',v):
                    e.set(k,v[:3]+'80'+v[5:])
    return n
a=normalized(a,ap,False)
z=normalized(z,zp,True)
aa=a.find('application');za=z.find('application')
assert aa is not None and za is not None
def signature(e):
    return (e.tag,tuple(sorted(e.attrib.items())),(e.text or '').strip(),tuple(signature(c) for c in e))
conflicts=[]
def conflict(kind,where,left,right):
    conflicts.append({'kind':kind,'location':where,'airbnb':left,'zaritalk':right})
# Do not discard either application contract. Only a draft is generated when unresolved.
for scope,left,right in [('manifest',a,z),('application',aa,za)]:
    for k,v in right.attrib.items():
        if scope=='manifest' and k=='package':continue
        if k not in left.attrib:left.set(k,v)
        elif left.get(k)!=v:conflict('attribute',scope+'/'+k,left.get(k),v)
def identity(e):
    if e.tag in ('uses-sdk','supports-screens','compatible-screens','queries'):return(e.tag,'')
    if A+'name' in e.attrib:return(e.tag,e.get(A+'name'))
    if A+'glEsVersion' in e.attrib:return(e.tag,e.get(A+'glEsVersion'))
    return(e.tag,repr(signature(e)))
def merge_children(dst,src,scope,skip=()):
    idx={identity(e):e for e in dst if e.tag not in skip}
    for e in src:
        if e.tag in skip:continue
        key=identity(e)
        if key not in idx:
            c=copy.deepcopy(e);dst.append(c);idx[key]=c
        elif signature(idx[key])!=signature(e):
            # Queries are additive; other conflicting declarations require explicit review.
            if e.tag=='queries':
                old={signature(x) for x in idx[key]}
                for x in e:
                    if signature(x) not in old:idx[key].append(copy.deepcopy(x));old.add(signature(x))
            else:conflict('element',scope+'/'+repr(key),ET.tostring(idx[key],encoding='unicode'),ET.tostring(e,encoding='unicode'))
merge_children(a,z,'manifest',('application',))
merge_children(aa,za,'application')
# Detect authorities and class-name uniqueness across every merged component.
components=collections.Counter(e.tag for e in aa if e.tag in class_tags)
authorities=collections.defaultdict(list)
for e in aa.findall('provider'):
    for auth in (e.get(A+'authorities') or '').split(';'):
        if auth:authorities[auth].append(e.get(A+'name'))
for auth,owners in authorities.items():
    if len(owners)>1:conflict('authority','provider/'+auth,owners[0],owners[1:])
original_security=[]
for mod in ('airbnb','zaritalk'):
    orig=parse(mod); app=orig.find('application')
    original_security.append({'module':mod,'root':dict(orig.attrib),'application':dict(app.attrib),'uses_sdk':[dict(e.attrib) for e in orig.findall('uses-sdk')],'permissions':[dict(e.attrib) for e in orig if e.tag in ('permission','permission-group','permission-tree','uses-permission','uses-permission-sdk-23')]})
# Explicitly keep both original contracts in separate files, including conflicting values.
out=root/'manifest-candidate';out.mkdir(exist_ok=True)
ET.indent(a)
ET.ElementTree(a).write(out/'merged-inspection.xml',encoding='utf-8',xml_declaration=True)
for mod in ('airbnb','zaritalk'):
    ET.ElementTree(parse(mod)).write(out/(mod+'-original.xml'),encoding='utf-8',xml_declaration=True)
report={'components':dict(components),'unresolved_conflicts':conflicts,'original_contracts':original_security,'original_split_requirements_preserved':True,'application_integration_verified':False,'installable':False}
(out/'manifest-report.json').write_text(json.dumps(report,indent=2,ensure_ascii=True))
print('MANIFEST_DRAFT_COMPONENTS',dict(components),flush=True)
print('MANIFEST_UNRESOLVED_CONFLICTS',len(conflicts),flush=True)
for c in conflicts:print('MANIFEST_CONFLICT',c['kind'],c['location'],str(c['airbnb'])[:300],str(c['zaritalk'])[:300],flush=True)
print('MANIFEST_INSPECTION_ONLY; application lifecycle, conflicts and split prerequisites unresolved')
