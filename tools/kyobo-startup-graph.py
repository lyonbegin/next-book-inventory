#!/usr/bin/env python3
"""Static Android startup dependency audit from actual baksmali output; no code rewriting."""
import argparse,collections,csv,hashlib,json,pathlib,re,struct,zipfile

def manifest(apk):
    with zipfile.ZipFile(apk) as z:b=z.read('AndroidManifest.xml')
    u16=lambda p:struct.unpack_from('<H',b,p)[0];u32=lambda p:struct.unpack_from('<I',b,p)[0]
    strings=[];stack=[];out={'components':[],'launchers':[],'providers':[],'startup_metadata':[]};pkg=''
    def lv8(p):v=b[p];return (((v&127)<<8)|b[p+1],p+2) if v&128 else (v,p+1)
    def lv16(p):v=u16(p);return (((v&32767)<<16)|u16(p+2),p+4) if v&32768 else (v,p+2)
    def st(i):return strings[i] if i<len(strings) else None
    def qualify(n):return pkg+n if n and n.startswith('.') else pkg+'.'+n if n and '.' not in n else n
    i=8
    while i+8<=len(b):
        typ,head,size=struct.unpack_from('<HHI',b,i);assert size>=8 and i+size<=len(b)
        if typ==1:
            n,_,flags,start,_=struct.unpack_from('<IIIII',b,i+8)
            for j in range(n):
                p=i+start+u32(i+head+4*j)
                if flags&256:_,p=lv8(p);l,p=lv8(p);strings.append(b[p:p+l].decode('utf8','replace'))
                else:l,p=lv16(p);strings.append(b[p:p+2*l].decode('utf-16-le','replace'))
        elif typ==0x102:
            name=st(u32(i+20));start,stride,count=struct.unpack_from('<HHH',b,i+24);attrs={}
            for j in range(count):
                p=i+16+start+j*stride;ns,nm,raw,_,_,tt,val=struct.unpack_from('<IIIHBBI',b,p)
                attrs[st(nm)]=st(raw) if raw!=0xffffffff else st(val) if tt==3 else (bool(val) if tt==18 else val)
            item={'tag':name,'attrs':attrs,'actions':[],'categories':[]};stack.append(item)
            if name=='manifest':pkg=attrs.get('package','');out['package']=pkg
            elif name=='application':out['application']=qualify(attrs.get('name')) or 'android.app.Application'
            elif name in ('action','category'):
                for parent in reversed(stack[:-1]):
                    if parent['tag']=='intent-filter':parent['actions' if name=='action' else 'categories'].append(attrs.get('name'));break
            elif name=='meta-data':
                if attrs.get('value')=='androidx.startup' or str(attrs.get('name','')).endswith('Initializer'):
                    out['startup_metadata'].append({'class':qualify(attrs.get('name')),'parent':next((qualify(x['attrs'].get('name')) for x in reversed(stack[:-1]) if x['tag'] in ('provider','application')),None)})
        elif typ==0x103 and stack:
            item=stack.pop();n=item['tag'];a=item['attrs']
            if n=='intent-filter' and 'android.intent.action.MAIN' in item['actions'] and 'android.intent.category.LAUNCHER' in item['categories']:
                for parent in reversed(stack):
                    if parent['tag'] in ('activity','activity-alias'):parent['launcher']=True;break
            if n in ('activity','activity-alias','provider','service','receiver'):
                r={'kind':n,'class':qualify(a.get('name')),'target':qualify(a.get('targetActivity')),'process':a.get('process','default'),'initOrder':a.get('initOrder',0),'enabled':a.get('enabled',True)}
                out['components'].append(r)
                if n=='provider':out['providers'].append(r)
                if item.get('launcher'):out['launchers'].append(r)
        i+=size
    return out

def parse(root):
    classes={};methods={};cp=re.compile(r'^\.class[ \t]+(?:[^\n]*?[ \t])?(L[^;]+;)[ \t]*$',re.M);sp=re.compile(r'^\.super\s+(L[^;]+;)',re.M)
    mp=re.compile(r'^\.method\s+([^\n]+)\n(.*?)^\.end method',re.M|re.S)
    ip=re.compile(r'^\s*invoke-[\w/-]+\s+\{[^}]*\},\s*(L[^;]+;)->([^\s,]+)',re.M)
    for f in sorted(root.rglob('*.smali')):
        t=f.read_text(errors='replace');c=cp.search(t);s=sp.search(t)
        assert c, f'unparsed class declaration {f}'
        c=c[1];assert c not in classes,c;classes[c]={'super':s[1] if s else None,'file':str(f.relative_to(root)),'initializer':'.implements Landroidx/startup/Initializer;' in t}
        for m in mp.finditer(t):
            header=m[1].split();name=header[-1];body=m[2];key=c+'->'+name
            calls=[x[1]+'->'+x[2] for x in ip.finditer(body)]
            canonical='\n'.join(l.strip().split('    #',1)[0].rstrip() for l in body.splitlines() if l.strip() and not l.strip().startswith(('.line ','.local ','.end local','.restart local','.prologue','#')))
            methods[key]={'class':c,'name':name,'calls':calls,'sha256':hashlib.sha256(canonical.encode()).hexdigest(),'native':'native' in header,'abstract':'abstract' in header}
    return classes,methods

def descriptor(name):return 'L'+name.replace('.','/')+';' if name else None

def resolve(key,classes,methods):
    c,_,m=key.partition('->');seen=set()
    while c and c not in seen:
        seen.add(c);k=c+'->'+m
        if k in methods:return k
        c=classes.get(c,{}).get('super')
    return None

def roots(man,classes,methods):
    raw=[]
    for kind,name,ms in [('application',man['application'],['<clinit>()V','<init>()V','attachBaseContext(Landroid/content/Context;)V','onCreate()V'])]+[(f'provider:{p["process"]}',p['class'],['<clinit>()V','<init>()V','onCreate()Z']) for p in man['providers']]+[('launcher',p['target'] or p['class'],['<clinit>()V','<init>()V','onCreate(Landroid/os/Bundle;)V']) for p in man['launchers']]+[('androidx-startup',p['class'],['create(Landroid/content/Context;)Ljava/lang/Object;','dependencies()Ljava/util/List;']) for p in man['startup_metadata']]:
        for m in ms:
            if name:
                requested=descriptor(name)+'->'+m;actual=resolve(requested,classes,methods)
                raw.append({'kind':kind,'component':name,'requested':requested,'resolved':actual})
    return raw

def audit(apk,root,out):
    man=manifest(apk);cs,ms=parse(root)
    with zipfile.ZipFile(apk) as z:expected=sum(struct.unpack_from('<I',z.read(n),96)[0] for n in z.namelist() if re.fullmatch(r'classes\d*\.dex',n))
    assert len(cs)==expected,(len(cs),expected)
    rs=roots(man,cs,ms);depth={};q=collections.deque();edges=[];root_calls=[]
    for r in rs:
        k=r['resolved']
        if k:
            if k not in depth:depth[k]=0;q.append(k)
            for i,c in enumerate(ms[k]['calls'],1):root_calls.append([r['kind'],r['component'],k,i,c,resolve(c,cs,ms) or 'external-or-unresolved'])
    while q:
        k=q.popleft();d=depth[k]
        for ordinal,c in enumerate(ms[k]['calls'],1):
            target=resolve(c,cs,ms);edges.append([d,k,ordinal,c,target or 'external-or-unresolved'])
            if target and target not in depth:depth[target]=d+1;q.append(target)
    out.mkdir(parents=True,exist_ok=True)
    def write_csv(name,header,rows):
        with (out/name).open('w',newline='') as f:w=csv.writer(f);w.writerow(header);w.writerows(rows)
    (out/'manifest-startup.json').write_text(json.dumps(man,indent=2));(out/'roots.json').write_text(json.dumps(rs,indent=2));write_csv('root-calls.csv',['root_kind','component','method','order','call','resolved'],root_calls)
    write_csv('startup-edges.csv',['depth','caller','order','call','resolved'],edges)
    write_csv('reachable-methods.csv',['depth','method','body_sha256','native'],[[d,k,ms[k]['sha256'],ms[k]['native']] for k,d in sorted(depth.items(),key=lambda x:(x[1],x[0]))])
    summary={'package':man['package'],'application':man['application'],'launchers':man['launchers'],'providers':len(man['providers']),'startup_metadata':len(man['startup_metadata']),'classes':len(cs),'all_methods':len(ms),'roots':len(rs),'resolved_roots':sum(bool(r['resolved']) for r in rs),'reachable_static_closure':len(depth),'edges':len(edges),'external_or_unresolved_edges':sum(e[4]=='external-or-unresolved' for e in edges)}
    (out/'summary.json').write_text(json.dumps(summary,indent=2));return summary,cs,ms,depth

def main():
    p=argparse.ArgumentParser();p.add_argument('--store-apk',type=pathlib.Path,required=True);p.add_argument('--ebook-apk',type=pathlib.Path,required=True);p.add_argument('--store-smali',type=pathlib.Path,required=True);p.add_argument('--ebook-smali',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
    S,sc,sm,sd=audit(a.store_apk,a.store_smali,a.out/'store');E,ec,em,ed=audit(a.ebook_apk,a.ebook_smali,a.out/'ebook');shared=set(sd)&set(ed);same=sorted(k for k in shared if sm[k]['sha256']==em[k]['sha256']);different=sorted(shared-set(same));
    with (a.out/'common-startup-methods.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['method','store_depth','ebook_depth','same_normalized_body','classification']);
        for k in sorted(shared):
            # Identical code is only a candidate: state, configuration and dependencies still require verification.
            w.writerow([k,sd[k],ed[k],k in same,'candidate-review' if k in same else 'separate-implementation'])
    r={'store':S,'ebook':E,'duplicate_class_names':len(set(sc)&set(ec)),'reachable_shared_method_signatures':len(shared),'shared_same_normalized_body':len(same),'shared_different_body':len(different),'limits':'Static invoke scan to fixed-point closure; no depth cap; virtual dispatch, native implementation, reflection, dynamic registration and runtime execution not proven.'};(a.out/'comparison.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2),flush=True)
if __name__=='__main__':main()
