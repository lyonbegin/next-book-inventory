"""Read-only multi-module APK preflight: class collisions, launcher presence, native names.
No class or APK is changed. Android binary manifest and DEX headers are decoded locally.
"""
import argparse,collections,io,json,re,struct,zipfile
from pathlib import Path
U16=lambda b,p:struct.unpack_from('<H',b,p)[0]
U32=lambda b,p:struct.unpack_from('<I',b,p)[0]
def dexclasses(b):
    if b[:4]!=b'dex\n':raise ValueError('not DEX')
    ns,so=U32(b,56),U32(b,60);nt,to=U32(b,64),U32(b,68);nc,co=U32(b,96),U32(b,100)
    if so+4*ns>len(b) or to+4*nt>len(b) or co+32*nc>len(b):raise ValueError('DEX table out of bounds')
    def string(i):
        if i>=ns:raise ValueError('string index out of bounds')
        p=U32(b,so+4*i)
        for _ in range(5):
            val=b[p];p+=1
            if val<128:break
        end=b.index(0,p);return b[p:end].decode('utf-8','replace')
    def typ(i):
        if i>=nt:raise ValueError('type index out of bounds')
        return string(U32(b,to+4*i))
    return {typ(U32(b,co+32*i)) for i in range(nc)}
def len8(b,p):return (((b[p]&127)<<8)|b[p+1],p+2) if b[p]&128 else (b[p],p+1)
def manifest(b):
    p=U16(b,2);ss=[];stack=[];nodes=[]
    while p<len(b):
        t,h,n=struct.unpack_from('<HHI',b,p)
        if not 8<=h<=n or p+n>len(b):raise ValueError('invalid XML chunk')
        if t==1:
            cnt=U32(b,p+8);flags=U32(b,p+16);start=p+U32(b,p+20)
            for i in range(cnt):
                q=start+U32(b,p+h+4*i)
                if flags&256:
                    _,q=len8(b,q);l,q=len8(b,q);ss.append(b[q:q+l].decode('utf8','replace'))
                else:
                    l=U16(b,q);q+=2
                    if l&32768:l=((l&32767)<<16)|U16(b,q);q+=2
                    ss.append(b[q:q+2*l].decode('utf-16le','replace'))
        elif t==0x102:
            x=p+h;name=ss[U32(b,x+4)];start=x+U16(b,x+8);stride=U16(b,x+10);cnt=U16(b,x+12);d={}
            for i in range(cnt):
                q=start+i*stride;_,k,raw=struct.unpack_from('<III',b,q);typ=b[q+15];v=U32(b,q+16)
                d[ss[k]]=ss[raw] if raw!=0xffffffff else ss[v] if typ==3 else v
            node={'tag':name,'attrs':d,'parent':stack[-1] if stack else None};nodes.append(node);stack.append(len(nodes)-1)
        elif t==0x103:stack.pop()
        p+=n
    return nodes
def fqcn(s,pkg):return pkg+s if s.startswith('.') else pkg+'.'+s if '.' not in s else s
def collect(paths):
    classes=collections.Counter();native=set();components=[];launchers=[];apps=[];packages=set();dexfiles=0
    for path in paths:
        with zipfile.ZipFile(path) as z:
            ns=z.namelist();nodes=manifest(z.read('AndroidManifest.xml'));pkg=nodes[0]['attrs']['package'];packages.add(pkg)
            for i,x in enumerate(nodes):
                a=x['attrs'];tag=x['tag'];name=a.get('name')
                if tag=='application' and isinstance(name,str):apps.append(fqcn(name,pkg))
                if tag in ('activity','activity-alias','service','receiver','provider') and isinstance(name,str):
                    components.append((tag,fqcn(name,pkg),a.get('authorities')))
                    filters=[j for j,y in enumerate(nodes) if y['parent']==i and y['tag']=='intent-filter']
                    for j in filters:
                        vals={y['attrs'].get('name') for y in nodes if y['parent']==j}
                        if {'android.intent.action.MAIN','android.intent.category.LAUNCHER'}<=vals:launchers.append(fqcn(a.get('targetActivity',name),pkg))
            for n in ns:
                if re.fullmatch(r'classes\d*\.dex',n):classes.update(dexclasses(z.read(n)));dexfiles+=1
                elif n.startswith('lib/') and n.endswith('.so'):native.add(n)
    def desc(x):return 'L'+x.replace('.','/')+';'
    absent=[{'type':t,'class':c} for t,c,_ in components if t!='activity-alias' and desc(c) not in classes]
    return {'packages':sorted(packages),'dex_files':dexfiles,'unique_classes':len(classes),'classes_defined_multiple_times':sum(v>1 for v in classes.values()),'application':[{'class':a,'in_dex':desc(a) in classes} for a in sorted(set(apps))],'launcher':[{'class':a,'in_dex':desc(a) in classes} for a in sorted(set(launchers))],'components':dict(collections.Counter(t for t,_,_ in components)),'missing_components':absent,'native_libraries':sorted(native),'provider_authorities':sorted({str(a) for t,_,a in components if t=='provider' and a})},set(classes),native

def audit(groups):
    result={}; allclasses={}; natives={}
    for k,paths in groups.items():result[k],allclasses[k],natives[k]=collect(paths)
    pair={};keys=list(groups)
    for i,k in enumerate(keys):
        for j in keys[i+1:]:
            overlap=allclasses[k]&allclasses[j];pfx=collections.Counter('/'.join(s.split('/')[:3]) for s in overlap)
            pair[k+'__'+j]={'shared_class_names':len(overlap),'top_namespaces':pfx.most_common(20),'native_path_collisions':sorted(natives[k]&natives[j]),'provider_authority_collisions':sorted(set(result[k]['provider_authorities'])&set(result[j]['provider_authorities']))}
    return {'modules':result,'pairs':pair}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--host',nargs='+',required=True);p.add_argument('--millie',nargs='+',required=True);p.add_argument('--willa',nargs='+',required=True);p.add_argument('--output',required=True)
    a=p.parse_args();groups={k:getattr(a,k) for k in ('host','millie','willa')}
    with zipfile.ZipFile(a.host[0]) as z:
        if 'assets/modules/store/base.apk' in z.namelist():groups['embedded_store']=[io.BytesIO(z.read('assets/modules/store/base.apk'))]
    r=audit(groups);Path(a.output).write_text(json.dumps(r,ensure_ascii=False,indent=2))
