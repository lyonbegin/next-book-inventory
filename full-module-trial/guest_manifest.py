"""Attach internal components under private process names and retain a single launcher."""
import struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'activity-all-trial'))
from manifest_tools import parse,make_pool,NIL,U32

def merge(host,parts):
    hc,hs,hd,hm,hn=parse(host)
    uri='http://schemas.android.com/apk/res/android'
    def intern(s,rid=0):
        for i in indices.get((s,rid),[]):return i
        i=len(hs);hs.append(s)
        b=s.encode('utf-16le')
        hd.append(struct.pack('<H',len(b)//2)+b+b'\0\0')
        if rid:hm.extend([0]*(i+1-len(hm)));hm[i]=rid
        indices[s,rid]=[i]
        return i
    indices={}
    for i,s in enumerate(hs):indices.setdefault((s,hm[i] if i<len(hm) else 0),[]).append(i)
    attrs={'name':0x1010003,'process':0x1010011,'theme':0x1010000,'exported':0x1010010,'authorities':0x1010018}
    def attr(key,value):
        typ,v=(3,intern(value)) if isinstance(value,str) else value
        return struct.pack('<IIIHBBI',intern(uri),intern(key,attrs[key]),v if typ==3 else NIL,8,0,typ,v)
    def direct(nodes):
        stack=[]
        for pos,t,k,a in nodes:
            if t==258:stack.append((pos,k,a))
            else:
                start,tag,meta=stack.pop()
                if len(stack)==2 and stack[-1][1]=='application':yield start,pos,tag,meta
    components={'activity','service','receiver','provider'}
    known={a.get('name') for _,_,k,a in direct(hn) if k in components}
    metadata={a.get('name') for _,_,k,a in direct(hn) if k=='meta-data'}
    added=[];report={}
    for owner,xml in parts.items():
        sc,ss,sd,sm,sn=parse(xml)
        theme=next(a['theme'] for _,t,k,a in sn if t==258 and k=='application')
        def idx(i):return NIL if i==NIL else intern(ss[i],sm[i] if i<len(sm) else 0)
        stats={'aliases':0,'skipped_metadata':0}
        for start,end,tag,a in direct(sn):
            name=a.get('name')
            changes={}
            if tag=='meta-data':
                if name in metadata:
                    stats['skipped_metadata']+=1
                    continue
                metadata.add(name)
            elif tag in components:
                if not name:raise ValueError(tag)
                if name in known:
                    name='kr.reader.unified.alias.'+owner+'.'+name
                    stats['aliases']+=1
                known.add(name)
                changes={'name':name,'exported':(18,0),'process':':'+owner}
                if tag=='provider':
                    changes['authorities']='com.kyobo.ebook.common.b2c.'+owner+'.'+str(start)
                if tag=='activity' and 'theme' not in a:changes['theme']=theme
                stats[tag]=stats.get(tag,0)+1
            else:continue
            depth=0
            for pos in range(start,end+1):
                t,x=sc[pos]
                if t not in (258,259):raise ValueError(t)
                # Do not register foreign external routes, launchers or broadcast filters.
                if t==258 and ss[U32(x,20)]=='intent-filter':depth+=1
                if depth:
                    if t==259 and ss[U32(x,20)]=='intent-filter':depth-=1
                    continue
                y=bytearray(x)
                for q in (12,16,20):struct.pack_into('<I',y,q,idx(U32(y,q)))
                if t==258:
                    st,stride,count=struct.unpack_from('<HHH',y,24)
                    assert stride==20 and not any(y[30:36])
                    rows=[]
                    for j in range(count):
                        p=16+st+j*stride
                        key=ss[U32(y,p+4)]
                        if pos==start and key in changes:continue
                        for q in (0,4,8):struct.pack_into('<I',y,p+q,idx(U32(y,p+q)))
                        if y[p+15]==3:struct.pack_into('<I',y,p+16,idx(U32(y,p+16)))
                        rows.append(bytes(y[p:p+stride]))
                    if pos==start:rows.extend(attr(k,v) for k,v in changes.items())
                    rows.sort(key=lambda r:hm[U32(r,4)] if U32(r,4)<len(hm) else 0)
                    y[16+st:]=b''.join(rows)
                    struct.pack_into('<H',y,28,len(rows));struct.pack_into('<I',y,4,len(y))
                added.append(bytes(y))
        report[owner]=stats
    # Integration-owned private services report real Android startup completion.
    # They are not exported and never replace an original entry activity.
    for owner,leaf in [('millie','Millie'),('willa','Willa')]:
        name='kr.reader.unified.GuestStartupService
    body=[]
    for i,(t,x) in enumerate(hc):
        if i==end:body.extend(added)
        if t==1:x=make_pool(hd)
        if t==0x180:x=struct.pack('<HHI',t,8,8+4*len(hm))+struct.pack('<'+'I'*len(hm),*hm)
        body.append(x)
    b=b''.join(body)
    result=struct.pack('<HHI',3,8,len(b)+8)+b
    nodes=parse(result)[-1]
    assert sum(t==258 and k=='category' and a.get('name')=='android.intent.category.LAUNCHER' for _,t,k,a in nodes)==1
    for owner,leaf in [('millie','Millie'),('willa','Willa')]:
        name='kr.reader.unified.GuestStartupService
+leaf
        tag=intern('service')
        rows=[attr('name',name),attr('process',':'+owner),attr('exported',(18,0))]
        rows.sort(key=lambda r:hm[U32(r,4)] if U32(r,4)<len(hm) else 0)
        start=struct.pack('<HHIIIIIHHHHHH',258,16,36+20*len(rows),0,NIL,NIL,tag,20,20,len(rows),0,0,0)
        endtag=struct.pack('<HHIIIII',259,16,24,0,NIL,NIL,tag)
        assert len(start)==36 and len(endtag)==24
        added.extend([start+b''.join(rows),endtag])
        report[owner]['startup_readiness_service']=name
    end=next(p for p,t,k,_ in hn if t==259 and k=='application')
    body=[]
    for i,(t,x) in enumerate(hc):
        if i==end:body.extend(added)
        if t==1:x=make_pool(hd)
        if t==0x180:x=struct.pack('<HHI',t,8,8+4*len(hm))+struct.pack('<'+'I'*len(hm),*hm)
        body.append(x)
    b=b''.join(body)
    result=struct.pack('<HHI',3,8,len(b)+8)+b
    nodes=parse(result)[-1]
    assert sum(t==258 and k=='category' and a.get('name')=='android.intent.category.LAUNCHER' for _,t,k,a in nodes)==1
    return result,report
+leaf
        match=[a for _,_,k,a in direct(nodes) if k=='service' and a.get('name')==name]
        assert len(match)==1 and match[0].get('process')==':'+owner, name
    return result,report
+leaf
        tag=intern('service')
        rows=[attr('name',name),attr('process',':'+owner),attr('exported',(18,0))]
        rows.sort(key=lambda r:hm[U32(r,4)] if U32(r,4)<len(hm) else 0)
        start=struct.pack('<HHIIIIIHHHHHH',258,16,36+20*len(rows),0,NIL,NIL,tag,20,20,len(rows),0,0,0)
        endtag=struct.pack('<HHIIIII',259,16,24,0,NIL,NIL,tag)
        assert len(start)==36 and len(endtag)==24
        added.extend([start+b''.join(rows),endtag])
        report[owner]['startup_readiness_service']=name
    end=next(p for p,t,k,_ in hn if t==259 and k=='application')
    body=[]
    for i,(t,x) in enumerate(hc):
        if i==end:body.extend(added)
        if t==1:x=make_pool(hd)
        if t==0x180:x=struct.pack('<HHI',t,8,8+4*len(hm))+struct.pack('<'+'I'*len(hm),*hm)
        body.append(x)
    b=b''.join(body)
    result=struct.pack('<HHI',3,8,len(b)+8)+b
    nodes=parse(result)[-1]
    assert sum(t==258 and k=='category' and a.get('name')=='android.intent.category.LAUNCHER' for _,t,k,a in nodes)==1
    return result,report
