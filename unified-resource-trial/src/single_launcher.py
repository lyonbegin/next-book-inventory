"""Remove duplicate launcher advertisements, never remove Activity registrations."""
import collections, hashlib, json, re, struct, sys, zipfile
from pathlib import Path
from manifest_tools import parse

KEEP='testmungo.mok.android.ui.activity.intro.IntroActivity'
LAUNCHER='android.intent.category.LAUNCHER'
MAIN='android.intent.action.MAIN'
def inspect(b):
    chunks,_,_,_,nodes = parse(b)
    stack=[];components=[];filters=[]
    for pos,t,tag,attrs in nodes:
        if t==0x102:
            item={'pos':pos,'tag':tag,'attrs':attrs,'children':[]}
            if stack:stack[-1]['children'].append(item)
            stack.append(item)
        else:
            item=stack.pop();assert item['tag']==tag;item['end']=pos
            if tag in ('activity','activity-alias'):
                components.append((tag,item['attrs']))
                for f in item['children']:
                    if f['tag']!='intent-filter':continue
                    cats=[c for c in f['children'] if c['tag']=='category' and c['attrs'].get('name')==LAUNCHER]
                    if cats:filters.append((item,f,cats))
    assert not stack
    return chunks,components,filters
def fix(b):
    chunks,components,filters=inspect(b);drop=set();removed=[]
    keep=[x for x in filters if x[0]['attrs'].get('name')==KEEP]
    assert len(keep)==1 and any(c['tag']=='action' and c['attrs'].get('name')==MAIN for c in keep[0][1]['children'])
    for act,f,cats in filters:
        if act['attrs'].get('name')==KEEP:continue
        others=[c for c in f['children'] if c not in cats]
        if not others or all(c['tag']=='action' and c['attrs'].get('name')==MAIN for c in others):
            drop.update(range(f['pos'],f['end']+1))
        else:
            for c in cats:drop.update(range(c['pos'],c['end']+1))
        removed.append(act['attrs'].get('name'))
    raw=b''.join(x for i,(_,x) in enumerate(chunks) if i not in drop)
    out=struct.pack('<HHI',3,8,8+len(raw))+raw
    _,after,remaining=inspect(out)
    assert sorted(components,key=lambda x:x[1].get('name',''))==sorted(after,key=lambda x:x[1].get('name',''))
    assert len(remaining)==1 and remaining[0][0]['attrs']['name']==KEEP
    return out,{'launcher_before':[x[0]['attrs']['name'] for x in filters],'launcher_after':[KEEP],'removed_launcher_advertisements':removed,'activity_registrations_preserved':len(after)}
def signature(n):
    return bool(re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',n,re.I))
def verify(before,after):
    with zipfile.ZipFile(before) as a,zipfile.ZipFile(after) as b:
        old={n for n in a.namelist() if n!='AndroidManifest.xml' and not signature(n)}
        new={n for n in b.namelist() if n!='AndroidManifest.xml' and not signature(n)}
        assert old==new
        assert all(a.read(n)==b.read(n) for n in old)
        _,_,filters=inspect(b.read('AndroidManifest.xml'))
        assert len(filters)==1 and filters[0][0]['attrs']['name']==KEEP
        return {'unchanged_entries':len(old),'manifest_only_change':True}
if __name__=='__main__':
    mode,source,target,report=sys.argv[1:]
    if mode=='patch':
        with zipfile.ZipFile(source) as a,zipfile.ZipFile(target,'w') as b:
            manifest,result=fix(a.read('AndroidManifest.xml'))
            for i in a.infolist():
                if not signature(i.filename):
                    b.writestr(i,manifest if i.filename=='AndroidManifest.xml' else a.read(i.filename))
        result.update(verify(source,target))
    else:
        assert mode=='verify';result=verify(source,target)
    Path(report).write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
