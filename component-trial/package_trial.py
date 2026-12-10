#!/usr/bin/env python3
"""Copy the non-exported SDK discovery registration (no UI or app identity edits).
Original resource indices and all existing host XML nodes remain byte-identical.
"""
import json,struct
U32=lambda b,p:struct.unpack_from('<I',b,p)[0]
NIL=0xffffffff
SERVICE='com.google.firebase.components.ComponentDiscoveryService'
PREFIX='com.google.firebase.components:'
VALUE='com.google.firebase.components.ComponentRegistrar'

def chunks(b):
    assert struct.unpack_from('<HHI',b,0)==(3,8,len(b))
    p=8; out=[]
    while p<len(b):
        t,h,s=struct.unpack_from('<HHI',b,p)
        assert 8<=h<=s and p+s<=len(b)
        out.append((t,b[p:p+s]));p+=s
    assert p==len(b)
    return out

def pool(b):
    t,h,s,n,styles,flags,start,styleoff=struct.unpack_from('<HHIIIIII',b)
    assert t==1 and h==28 and styles==0 and styleoff==0 and flags==0
    strings=[]; data=[]
    for i in range(n):
        p=start+U32(b,h+4*i); length=struct.unpack_from('<H',b,p)[0]
        assert length<32768
        end=p+2+length*2+2
        assert b[end-2:end]==b'\0\0'
        strings.append(b[p+2:end-2].decode('utf-16le'));data.append(b[p:end])
    return strings,data

def make_pool(data):
    n=len(data);off=0; offsets=[]
    for d in data:offsets.append(off);off+=len(d)
    raw=b''.join(data);raw+=b'\0'*(-len(raw)%4)
    start=28+4*n
    return struct.pack('<HHIIIIII',1,28,start+len(raw),n,0,0,start,0)+struct.pack('<'+'I'*n,*offsets)+raw

def parse(b):
    c=chunks(b); strings,data=pool(next(x for t,x in c if t==1))
    rm=next(x for t,x in c if t==0x180)
    m=[U32(rm,p) for p in range(8,len(rm),4)]
    def s(i):return strings[i] if i!=NIL else None
    def nodes():
        for pos,(t,x) in enumerate(c):
            if t not in (0x102,0x103):continue
            tag=s(U32(x,20));attrs={}
            if t==0x102:
                st,stride,cnt=struct.unpack_from('<HHH',x,24)
                assert stride==20
                for j in range(cnt):
                    ns,nm,raw,sz,z,typ,val=struct.unpack_from('<IIIHBBI',x,16+st+j*stride)
                    assert sz==8 and z==0
                    attrs[s(nm)]=s(val) if typ==3 else (typ,val)
            yield pos,t,tag,attrs
    return c,strings,data,m,list(nodes())

def patch(host,ebook):
    hc,hs,hd,hm,hn=parse(host);ec,es,ed,em,en=parse(ebook)
    stack=[];start=end=None; regs=[]
    for pos,t,tag,attrs in en:
        if t==0x102:
            stack.append(tag)
            if tag=='service' and attrs.get('name')==SERVICE:
                assert start is None and attrs.get('exported')==(18,0)
                assert set(attrs)=={'name','exported','directBootAware'}
                start=pos
            elif start is not None and end is None:
                assert tag=='meta-data' and set(attrs)=={'name','value'} and attrs['value']==VALUE and attrs['name'].startswith(PREFIX)
                regs.append(attrs['name'])
        else:
            assert stack.pop()==tag
            if tag=='service' and start is not None and end is None:end=pos
    assert start is not None and end is not None and regs and len(set(regs))==len(regs)
    assert not any(t==0x102 and a.get('name')==SERVICE for _,t,_,a in hn)
    insert=[pos for pos,t,tag,a in hn if t==0x103 and tag=='application']
    assert len(insert)==1
    def mapidx(i):
        if i==NIL:return i
        val=es[i]
        rid=em[i] if i<len(em) else 0
        matches=[j for j,v in enumerate(hs) if v==val and (hm[j] if j<len(hm) else 0)==rid]
        if matches:return matches[0]
        assert rid==0,('unmapped attribute ID',val,hex(rid))
        j=len(hs);hs.append(val);hd.append(ed[i]);return j
    sub=[]
    for t,x in ec[start:end+1]:
        assert t in (0x102,0x103)
        y=bytearray(x)
        for p in [12,16,20]:struct.pack_into('<I',y,p,mapidx(U32(y,p)))
        if t==0x102:
            st,stride,cnt=struct.unpack_from('<HHH',y,24)
            for j in range(cnt):
                p=16+st+j*stride
                for k in (0,4,8):struct.pack_into('<I',y,p+k,mapidx(U32(y,p+k)))
                if y[p+15]==3:struct.pack_into('<I',y,p+16,mapidx(U32(y,p+16)))
                else:assert y[p+15]==18
        sub.append(bytes(y))
    body=[]
    for i,(t,x) in enumerate(hc):
        if i==insert[0]:body.extend(sub)
        body.append(make_pool(hd) if t==1 else x)
    body=b''.join(body);result=struct.pack('<HHI',3,8,len(body)+8)+body
    _,_,_,_,nodes=parse(result)
    new=[a for _,t,tag,a in nodes if t==0x102 and a.get('name')==SERVICE]
    assert len(new)==1 and new[0]['exported']==(18,0)
    # Ensure all preexisting nodes retain both attributes and their order.
    orig=[x[1:] for x in hn]
    current=[x[1:] for x in nodes]
    idx=next(i for i,x in enumerate(current) if x[0]==0x102 and x[2].get('name')==SERVICE)
    assert current[:idx]+current[idx+2+2*len(regs):]==orig
    return result,{'service':SERVICE,'registrars':regs,'exported':False,'existing_nodes_unchanged':True}


def register_launch_targets(manifest, ebook):
    """Register each original Activity as an internal component; keep one launcher.
    Resource-valued themes are applied in the module's context and never resolved by host."""
    hc,hs,hd,hm,hn=parse(manifest);ec,es,ed,em,en=parse(ebook)
    original=[a for _,t,tag,a in en if t==0x102 and tag=='activity']
    assert len(original)==64 and len({a['name'] for a in original})==64
    host_names={a.get('name') for _,t,tag,a in hn if t==0x102 and tag=='activity'}
    assert not host_names & {a['name'] for a in original}
    def idx(value,rid=0):
        matches=[i for i,v in enumerate(hs) if v==value and (hm[i] if i<len(hm) else 0)==rid]
        if matches:return matches[0]
        i=len(hs);hs.append(value);raw=value.encode('utf-16le')
        hd.append(struct.pack('<H',len(raw)//2)+raw+b'\0\0')
        if rid:
            hm.extend([0]*(i+1-len(hm)));hm[i]=rid
        return i
    ns=idx('http://schemas.android.com/apk/res/android')
    tag=idx('activity')
    exp=idx('exported',0x01010010)
    records=[];expected=[]
    for pos,t,kind,a in en:
        if t!=0x102 or kind!='activity':continue
        node=ec[pos][1]; st,stride,count=struct.unpack_from('<HHH',node,24)
        attrs=[]
        for j in range(count):
            off=16+st+j*stride
            nspace,nm,raw,sz,z,typ,v=struct.unpack_from('<IIIHBBI',node,off)
            name=es[nm]
            if name=='exported' or (typ==1 and v>>24!=1):
                # The original module theme and other resource refs are not host resource IDs.
                continue
            assert nspace!=NIL and sz==8 and z==0
            new_name=idx(name,em[nm] if nm<len(em) else 0)
            new_raw=idx(es[raw]) if raw!=NIL else NIL
            new_val=idx(es[v]) if typ==3 else v
            attrs.append((new_name,struct.pack('<IIIHBBI',ns,new_name,new_raw,8,0,typ,new_val)))
        attrs.append((exp,struct.pack('<IIIHBBI',ns,exp,NIL,8,0,18,0)))
        attrs.sort(key=lambda item:hm[item[0]] if item[0]<len(hm) else 0)
        raw=b''.join(x[1] for x in attrs)
        start=struct.pack('<HHI',0x102,16,36+len(raw))+struct.pack('<IIIIHHHHHH',0,NIL,NIL,tag,20,20,len(attrs),0,0,0)+raw
        end=struct.pack('<HHIIIII',0x103,16,24,0,NIL,NIL,tag)
        records.extend([start,end]);expected.append(a['name'])
    insert=next(i for i,t,tag,a in hn if t==0x103 and tag=='application')
    parts=[]
    for i,(t,x) in enumerate(hc):
        if i==insert:parts.extend(records)
        if t==1:x=make_pool(hd)
        elif t==0x180:x=struct.pack('<HHI',0x180,8,8+4*len(hm))+struct.pack('<'+'I'*len(hm),*hm)
        parts.append(x)
    body=b''.join(parts);result=struct.pack('<HHI',3,8,len(body)+8)+body
    _,_,_,_,after=parse(result)
    added=[a for _,t,tag,a in after if t==0x102 and tag=='activity' and a.get('name') in expected]
    assert len(added)==64 and all(a['exported']==(18,0) for a in added)
    return result,{'registered_activities':expected,'count':len(expected),'all_private':True,'external_intent_filters_copied':False}

def set_activity_factory(manifest):
    c,ss,dd,rm,nn=parse(manifest)
    old='testmungo.androidx.core.app.CoreComponentFactory'
    new='kr.reader.unified.ModuleActivityFactory'
    pos=next(i for i,t,tag,a in nn if tag=='application' and t==0x102 and a.get('appComponentFactory')==old)
    if new not in ss:
        ss.append(new);raw=new.encode('utf-16le')
        dd.append(struct.pack('<H',len(raw)//2)+raw+b'\0\0')
    ni=ss.index(new)
    x=bytearray(c[pos][1]);st,stride,count=struct.unpack_from('<HHH',x,24)
    found=0
    for j in range(count):
        off=16+st+j*stride
        if ss[U32(x,off+4)]=='appComponentFactory':
            assert x[off+15]==3 and ss[U32(x,off+16)]==old
            struct.pack_into('<I',x,off+8,ni)
            struct.pack_into('<I',x,off+16,ni)
            found+=1
    assert found==1
    body=b''.join(make_pool(dd) if t==1 else bytes(x) if i==pos else z for i,(t,z) in enumerate(c))
    result=struct.pack('<HHI',3,8,len(body)+8)+body
    _,_,_,_,out=parse(result)
    expected=[(t,tag,dict(a,appComponentFactory=new) if t==0x102 and tag=='application' else a) for _,t,tag,a in nn]
    assert [(t,tag,a) for _,t,tag,a in out]==expected
    return result,{'old':old,'new':new,'other_manifest_nodes_unchanged':True}


import argparse,copy,hashlib,json,pathlib,re,zipfile
p=argparse.ArgumentParser();p.add_argument('--store',type=pathlib.Path,required=True);p.add_argument('--ebook',type=pathlib.Path,required=True);p.add_argument('--patched',type=pathlib.Path,required=True);p.add_argument('--dex-name',required=True);p.add_argument('--bridge',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--report',type=pathlib.Path,required=True);a=p.parse_args()
def signature(n):return re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',n,re.I)
with zipfile.ZipFile(a.store) as src,zipfile.ZipFile(a.out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as out:
 names=src.namelist();assert len(set(names))==len(names)
 assert a.dex_name in names and 'classes3.dex' not in names
 with zipfile.ZipFile(a.ebook) as eb:
  manifest_bytes,discovery=patch(src.read('AndroidManifest.xml'),eb.read('AndroidManifest.xml'))
  manifest_bytes,launch_target=register_launch_targets(manifest_bytes,eb.read('AndroidManifest.xml'))
  manifest_bytes,factory=set_activity_factory(manifest_bytes)
  from runtime_components import merge_runtime_components
  manifest_bytes,runtime=merge_runtime_components(manifest_bytes,eb.read("AndroidManifest.xml"),eb.read("resources.arsc"))
 for item in src.infolist():
  n=item.filename
  if signature(n):continue
  out.writestr(copy.copy(item),a.patched.read_bytes() if n==a.dex_name else manifest_bytes if n=='AndroidManifest.xml' else src.read(item))
 out.write(a.bridge,'classes3.dex')
 out.write(a.ebook,'assets/modules/ebook/base.apk',compress_type=zipfile.ZIP_STORED)
 with zipfile.ZipFile(a.ebook) as eb:
  added_native=[]
  for n in eb.namelist():
   if re.fullmatch(r'lib/[^/]+/[^/]+\.so',n):
    assert n not in names, f'Native name conflict: {n}'
    out.writestr(n,eb.read(n),compress_type=zipfile.ZIP_STORED)
    added_native.append(n)
 out.writestr('assets/modules/ebook/parts.tsv','base.apk\t'+hashlib.sha256(a.ebook.read_bytes()).hexdigest()+'\n')
with zipfile.ZipFile(a.store) as src,zipfile.ZipFile(a.out) as out:
 unchanged=[n for n in src.namelist() if not signature(n) and n not in (a.dex_name,'AndroidManifest.xml')]
 assert all(src.read(n)==out.read(n) for n in unchanged)
 assert out.testzip() is None
 a.report.write_text(json.dumps({'unchanged_entries':len(unchanged),'resources_identical':src.read('resources.arsc')==out.read('resources.arsc'),'modified_entries':[a.dex_name,'AndroidManifest.xml'],'manifest_discovery':discovery,'launch_target':launch_target,'component_factory':factory,'runtime_components':runtime,'added_entries':['classes3.dex','assets/modules/ebook/base.apk','assets/modules/ebook/parts.tsv']+added_native,'native_machine_code_unchanged':True},indent=2))


