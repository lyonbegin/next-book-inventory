"""Copy original services and receivers without changing their implementation.
Only resolve boolean resources needed by PackageManager, using source APK data.
Keep the original exposed/permission restrictions and child intent filters.
"""
import struct
from pathlib import Path
from manifest_tools import parse,make_pool,U32,NIL

def boolean_values(b):
    def chunks(start,end):
        while start<end:
            t,h,n=struct.unpack_from('<HHI',b,start)
            assert 8<=h<=n and start+n<=end
            yield start,t,h,n
            start+=n
    values={}
    for p,t,h,n in chunks(struct.unpack_from('<H',b,2)[0],len(b)):
        if t!=0x200:continue
        pkg=U32(b,p+8)
        for q,t2,h2,n2 in chunks(p+h,p+n):
            if t2!=0x201:continue
            if b[q+9]!=0:continue
            tid=b[q+8]
            for j in range(U32(b,q+12)):
                rid=pkg<<24|tid<<16|j
                if rid not in (0x7f050002,0x7f050003,0x7f050004):continue
                off=U32(b,q+h2+4*j)
                if off==NIL:continue
                p2=q+U32(b,q+16)+off
                sz,flags=struct.unpack_from('<HH',b,p2)
                assert not flags&1
                typ=flags>>8 if flags&8 else b[p2+sz+3]
                data=U32(b,p2+4 if flags&8 else p2+sz+4)
                assert typ==18
                values.setdefault(rid,set()).add(data)
    assert len(values)==3 and all(len(v)==1 for v in values.values()),values
    return {k:next(iter(v)) for k,v in values.items()}

def merge_runtime_components(host,ebook,arsc):
    hc,hs,hd,hm,hn=parse(host);ec,es,ed,em,en=parse(ebook)
    vals=boolean_values(arsc)
    host_package=next(a['package'] for _,t,tag,a in hn if t==0x102 and tag=='manifest')
    known={(tag,a.get('name')) for _,t,tag,a in hn if t==0x102}
    added=[];stack=[];blocks=[];perms=[]
    def idx(i):
        if i==NIL:return i
        s=es[i];rid=em[i] if i<len(em) else 0
        for j,v in enumerate(hs):
            if v==s and (hm[j] if j<len(hm) else 0)==rid:return j
        j=len(hs);hs.append(s);hd.append(ed[i])
        if rid:
            hm.extend([0]*(j+1-len(hm)));hm[j]=rid
        return j
    def literal(s,rid=0):
        for j,v in enumerate(hs):
            if v==s and (hm[j] if j<len(hm) else 0)==rid:return j
        j=len(hs);hs.append(s);raw=s.encode('utf-16le')
        hd.append(struct.pack('<H',len(raw)//2)+raw+b'\0\0')
        if rid:
            hm.extend([0]*(j+1-len(hm)));hm[j]=rid
        return j
    def clone(start,end):
        buf=[]
        for t,x in ec[start:end+1]:
            assert t in (0x102,0x103)
            y=bytearray(x)
            for p in (12,16,20):struct.pack_into('<I',y,p,idx(U32(y,p)))
            if t==0x102:
                st,stride,cnt=struct.unpack_from('<HHH',y,24)
                for j in range(cnt):
                    p=16+st+j*stride
                    name=es[U32(y,p+4)]
                    for k in (0,4,8):struct.pack_into('<I',y,p+k,idx(U32(y,p+k)))
                    typ=y[p+15];v=U32(y,p+16)
                    if typ==3:
                        if name=='authorities':
                            original=es[v]
                            prefix='com.kyobo.ebook.common.b2c.'
                            assert original.startswith(prefix)
                            replacement=host_package+'.ebook.'+original[len(prefix):]
                            j=literal(replacement)
                            struct.pack_into('<I',y,p+8,j);struct.pack_into('<I',y,p+16,j)
                        else:struct.pack_into('<I',y,p+16,idx(v))
                    elif typ==1 and v>>24==0x7f:
                        if name=='enabled' and v in vals:
                            y[p+15]=18;struct.pack_into('<I',y,p+8,NIL);struct.pack_into('<I',y,p+16,vals[v])
                        elif name=='resource' and v==0x7f170005:
                            # The FileProvider path ID is resolved against the module resources,
                            # not the host's remapped resource table.
                            struct.pack_into('<I',y,p+4,literal('value',0x01010024))
                            struct.pack_into('<I',y,p+8,NIL);y[p+15]=16
                        else:raise AssertionError((name,hex(v)))
            buf.append(bytes(y))
        return buf
    for pos,t,tag,a in en:
        if t==0x102:stack.append((pos,tag,a))
        else:
            start,k,attrs=stack.pop();assert k==tag
            name=attrs.get('name')
            if len(stack)==2 and stack[-1][1]=='application' and tag in ('service','receiver','provider') and (tag,name) not in known:
                blocks.extend(clone(start,pos));added.append({'kind':tag,'name':name,'original':attrs})
            if len(stack)==1 and tag=='uses-permission' and name in ('android.permission.FOREGROUND_SERVICE_DATA_SYNC','android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK') and (tag,name) not in known:
                perms.extend(clone(start,pos));added.append({'kind':tag,'name':name})
    assert sum(x['kind']=='service' for x in added)==17
    assert sum(x['kind']=='receiver' for x in added)==14
    assert sum(x['kind']=='provider' for x in added)==4
    assert sum(x['kind']=='uses-permission' for x in added)==2
    begin=next(i for i,t,k,a in hn if t==0x102 and k=='application')
    end=next(i for i,t,k,a in hn if t==0x103 and k=='application')
    body=[]
    for i,(t,x) in enumerate(hc):
        if i==begin:body.extend(perms)
        if i==end:body.extend(blocks)
        if t==1:x=make_pool(hd)
        if t==0x180:x=struct.pack('<HHI',0x180,8,8+4*len(hm))+struct.pack('<'+'I'*len(hm),*hm)
        body.append(x)
    body=b''.join(body);out=struct.pack('<HHI',3,8,8+len(body))+body
    *_,actual=parse(out)
    seen={(k,a.get('name')) for _,t,k,a in actual if t==0x102}
    assert all((a['kind'],a['name']) in seen for a in added)
    return out,{'added':added,'boolean_values':{hex(k):v for k,v in vals.items()}}
