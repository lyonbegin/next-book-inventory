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
    return separate_reader_tasks(result),report

def separate_reader_tasks(raw):
    """Give Millie and Welaaa separate tasks. Preserve explicitly customized affinities."""
    parts,strings,data,ids,nodes=parse(raw)
    uri=strings.index('http://schemas.android.com/apk/res/android')
    attr=ids.index(0x01010012)
    assert strings[attr]=='taskAffinity'
    host=next(a['package'] for _,t,k,a in nodes if t==258 and k=='manifest')
    for proc in (':millie',':willa'):
        affinity=host+'.reader.'+proc[1:]
        if affinity not in strings:
            strings.append(affinity)
            data.append(struct.pack('<H',len(affinity))+affinity.encode('utf-16le')+b'\0\0')
        index=strings.index(affinity)
        for pos,t,tag,a in nodes:
            if t!=258 or tag!='activity' or a.get('process')!=proc:continue
            if 'taskAffinity' in a:continue
            x=bytearray(parts[pos][1])
            start,stride,n=struct.unpack_from('<HHH',x,24)
            assert stride==20 and not any(x[30:36])
            off=16+start
            rows=[bytes(x[p:p+20]) for p in range(off,off+20*n,20)]
            rows.append(struct.pack('<IIIHBBI',uri,attr,index,8,0,3,index))
            rows.sort(key=lambda r:ids[U32(r,4)] if U32(r,4)<len(ids) else 0)
            x[off:]=b''.join(rows)
            struct.pack_into('<H',x,28,n+1)
            struct.pack_into('<I',x,4,len(x))
            parts[pos]=(t,bytes(x))
    body=b''.join(make_pool(data) if t==1 else x for t,x in parts)
    result=struct.pack('<HHI',3,8,8+len(body))+body
    assert len(parse(result)[-1])==len(nodes)
    return result
