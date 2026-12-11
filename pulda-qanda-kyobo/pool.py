"""Merge two binary resource tables into one host package while preserving host IDs.
All store entries get new IDs; every store name and physical resource path is namespaced.
This is a binary table transformation; aapt2 and independent decoders validate output.
"""
import argparse,collections,json,struct,zipfile
from pathlib import Path
U16=lambda b,p:struct.unpack_from('<H',b,p)[0]
U32=lambda b,p:struct.unpack_from('<I',b,p)[0]
def W(b,p,v):struct.pack_into('<I',b,p,v)
def chunks(b,start,end):
 while start<end:
  t,h,n=struct.unpack_from('<HHI',b,start)
  assert 8<=h<=n and start+n<=end,(start,t,h,n)
  yield t,b[start:start+n]
  start+=n
 assert start==end
def pad(b):return b+b'\0'*(-len(b)%4)
def length8(b,p):
 return (((b[p]&127)<<8)|b[p+1],p+2) if b[p]&128 else (b[p],p+1)
def enc8(n):
 assert n<32768
 return bytes([n]) if n<128 else bytes([128|(n>>8),n&255])
def encode(s,utf8):
 w=s.encode('utf-16le',errors='surrogatepass');n=len(w)//2
 if utf8:
  z=s.encode('utf8',errors='surrogatepass');return enc8(n)+enc8(len(z))+z+b'\0'
 return (struct.pack('<H',n) if n<32768 else struct.pack('<HH',0x8000|(n>>16),n&65535))+w+b'\0\0'
class Pool:
 def __init__(self,b):
  t,h,n,count,styles,flags,start,styleoff=struct.unpack_from('<HHIIIIII',b)
  assert t==1 and h==28 and n==len(b)
  self.utf8=bool(flags&256);self.names=[];self.raw=[]
  for i in range(count):
   p=start+U32(b,h+4*i);q=p
   if self.utf8:
    _,q=length8(b,q);size,q=length8(b,q);end=q+size;assert b[end]==0
    s=b[q:end].decode('utf8',errors='surrogatepass');end+=1
   else:
    size=U16(b,q);q+=2
    if size&32768:size=((size&32767)<<16)|U16(b,q);q+=2
    end=q+size*2;assert b[end:end+2]==b'\0\0'
    s=b[q:end].decode('utf-16le',errors='surrogatepass');end+=2
   self.names.append(s);self.raw.append(b[p:end])
  self.style_offsets=[U32(b,h+4*(count+i)) for i in range(styles)]
  self.styles=b[styleoff:] if styleoff else b''
 def add(self,s,raw=None):
  self.names.append(s);self.raw.append(raw if raw is not None else encode(s,self.utf8))
 def build(self):
  n=len(self.raw);offsets=[];at=0
  for s in self.raw:offsets.append(at);at+=len(s)
  data=pad(b''.join(self.raw));start=28+4*(n+len(self.style_offsets));styleoff=start+len(data) if self.style_offsets else 0
  body=struct.pack('<'+'I'*(n+len(self.style_offsets)),*(offsets+self.style_offsets))+data+self.styles
  return struct.pack('<HHIIIIII',1,28,28+len(body),n,len(self.style_offsets),256 if self.utf8 else 0,start,styleoff)+body
class Table:
 def __init__(self,b):
  assert struct.unpack_from('<HHII',b)==(2,12,len(b),1)
  roots=list(chunks(b,12,len(b)));assert [t for t,_ in roots]==[1,0x200]
  self.global_pool=Pool(roots[0][1]);pkg=roots[1][1];h=U16(pkg,2)
  assert h==288 and U32(pkg,8)==0x7f and U32(pkg,284)==0
  self.header=pkg[:h];self.package=pkg[12:268].decode('utf-16le').rstrip('\0')
  self.types=Pool(pkg[U32(pkg,268):U32(pkg,268)+U32(pkg,U32(pkg,268)+4)])
  self.keys=Pool(pkg[U32(pkg,276):U32(pkg,276)+U32(pkg,U32(pkg,276)+4)])
  self.spec={};self.config={};self.entries={}
  for t,x in chunks(pkg,h,len(pkg)):
   if t==1:continue
   tid=x[8];th=U16(x,2);cnt=U32(x,12)
   if t==0x202:
    assert th==16 and len(x)==th+4*cnt
    self.spec[tid]=[U32(x,th+4*i) for i in range(cnt)]
   elif t==0x201:
    assert x[9]==0 and th+4*cnt==U32(x,16)
    conf=x[20:th];key=(tid,conf);assert key not in self.config
    vals={}
    for i in range(cnt):
     o=U32(x,th+4*i)
     if o==0xffffffff:continue
     p=U32(x,16)+o;size=U16(x,p);flags=U16(x,p+2)
     assert not flags&8
     e=p+size+12*U32(x,p+12) if flags&1 else p+size+U16(x,p+size)
     assert e<=len(x)
     v=x[p:e];vals[i]=v
     rid=0x7f000000|(tid<<16)|i
     name=self.keys.names[U32(v,4)]
     assert self.entries.setdefault(rid,name)==name
    self.config[key]=(x[:th],vals)
   else:raise ValueError(hex(t))
 def build(self):
  tp=self.types.build();kp=self.keys.build()
  head=bytearray(self.header);W(head,268,len(head));W(head,272,len(self.types.names));W(head,276,len(head)+len(tp));W(head,280,len(self.keys.names))
  body=bytearray(tp+kp)
  for tid,flags in sorted(self.spec.items()):
   body+=struct.pack('<HHIBBHI',0x202,16,16+4*len(flags),tid,0,0,len(flags))+struct.pack('<'+'I'*len(flags),*flags)
   for (t,conf),(h,vals) in self.config.items():
    if t!=tid:continue
    offsets=[0xffffffff]*len(flags);payload=bytearray()
    for i,v in sorted(vals.items()):
     offsets[i]=len(payload);payload+=pad(v)
    hh=bytearray(h);hh[8]=tid;W(hh,12,len(offsets));W(hh,16,len(hh)+4*len(offsets));W(hh,4,len(hh)+4*len(offsets)+len(payload))
    body+=hh+struct.pack('<'+'I'*len(offsets),*offsets)+payload
  W(head,4,len(head)+len(body));global_pool=self.global_pool.build()
  return struct.pack('<HHII',2,12,12+len(global_pool)+len(head)+len(body),1)+global_pool+head+body
def rewrite_entry(raw,m,keybase,gbase,counts):
 x=bytearray(raw);W(x,4,U32(x,4)+keybase)
 def ref(p,label):
  v=U32(x,p)
  if v in m:W(x,p,m[v]);counts[label]+=1
  elif v>>24==0x7f:raise ValueError(('unmapped store table reference',hex(v),label))
 def val(p):
  t=x[p+3]
  if t==3:W(x,p+4,U32(x,p+4)+gbase);counts['string_index']+=1
  elif t in (1,2,7,8):ref(p+4,'typed_reference')
 if U16(x,2)&1:
  ref(8,'bag_parent')
  for i in range(U32(x,12)):
   p=U16(x,0)+i*12;ref(p,'bag_key');val(p+4)
 else:val(U16(x,0))
 return bytes(x)
def xml_remap(b,m):
 x=bytearray(b)
 p=U16(b,2)
 def ref(q):
  v=U32(x,q)
  if v in m:W(x,q,m[v])
  elif v>>24==0x7f:raise ValueError(('unmapped XML reference',hex(v)))
 while p<len(x):
  t,h,n=struct.unpack_from('<HHI',x,p)
  if t==0x180:
   for q in range(p+h,p+n,4):ref(q)
  elif t==0x102:
   ex=p+h;start=U16(x,ex+8);stride=U16(x,ex+10);count=U16(x,ex+12)
   for i in range(count):
    q=ex+start+i*stride+12
    if x[q+3] in (1,2,7,8):ref(q+4)
  elif t==0x104:
   q=p+h+4
   if x[q+3] in (1,2,7,8):ref(q+4)
  p+=n
 return bytes(x)

# Pulda/Qanda port. These are allocation rules, not a claim that every input table
# variant has been supported. Unsupported compact/sparse entries stop the build.
def allocate(host_ids,module_ids,host_type_by_name,module_type_by_id):
    reserved=set(host_ids)|set(module_ids)
    result={}
    for old in sorted(module_ids):
        kind=module_type_by_id[(old>>16)&255]
        typ=host_type_by_name[kind]
        # Prefer a new high entry region, but never wrap or reuse a source ID.
        used={x&65535 for x in reserved if (x>>16)&255==typ}
        candidate=max(used,default=-1)+1
        if candidate>65535:
            candidate=next((i for i in range(65536) if i not in used),None)
        if candidate is None:raise ValueError('Resource type exhausted: '+kind)
        new=0x7f000000|(typ<<16)|candidate
        assert new not in reserved
        reserved.add(new);result[old]=new
    return result

def append_style_pool(host,module,base):
    # Each style offset refers to a string's span list. Preserve existing host
    # span bytes and adjust only the new span name indices.
    if not module.style_offsets:return
    assert len(host.style_offsets)<=base
    host.style_offsets.extend([0xffffffff]*(base-len(host.style_offsets)))
    data=bytearray(module.styles)
    visited=set()
    for off in module.style_offsets:
        if off==0xffffffff:continue
        if off in visited:continue
        visited.add(off);p=off
        while True:
            assert p+4<=len(data)
            name=U32(data,p)
            if name==0xffffffff:break
            assert p+12<=len(data) and name<len(module.names)
            W(data,p,name+base);p+=12
    offset=len(host.styles)
    host.style_offsets.extend(0xffffffff if x==0xffffffff else x+offset for x in module.style_offsets)
    host.styles+=bytes(data)

def plan(host,store,outdir,prefix='pq_pulda_'):
    from pathlib import PurePosixPath
    outdir=Path(outdir);outdir.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(host) as hz,zipfile.ZipFile(store) as mz:
        e=Table(hz.read('resources.arsc'));s=Table(mz.read('resources.arsc'))
        assert e.package=='com.mathpresso.qanda',e.package
        assert s.package=='com.filledu.pulda2',s.package
        hnames={e.types.names[t-1]:t for t in e.spec}
        stype={t:s.types.names[t-1] for t in s.spec}
        for name in sorted(set(stype.values())-set(hnames)):
            slots=[i+1 for i,n in enumerate(e.types.names) if n==name and i+1 not in e.spec]
            if slots:tid=slots[0]
            else:
                tid=len(e.types.names)+1
                assert tid<256
                e.types.add(name)
            hnames[name]=tid
        m=allocate(e.entries,s.entries,hnames,stype)
        assert len(set(m.values()))==len(m)
        assert not set(m.values())&(set(e.entries)|set(s.entries))
        before=dict(e.entries)
        old_values={(t,c,i):v for (t,c),(_,vals) in e.config.items() for i,v in vals.items()}
        old_strings=list(e.global_pool.names);old_keys=list(e.keys.names);old_styles=e.global_pool.styles
        paths={n:str(PurePosixPath(n).with_name(prefix+PurePosixPath(n).name))
               for n in mz.namelist() if n.startswith('res/') and not n.endswith('/')}
        assert not set(paths.values())&set(hz.namelist())
        assert len(set(paths.values()))==len(paths)
        gb=len(e.global_pool.names);kb=len(e.keys.names);counts=collections.Counter()
        assert not s.keys.styles
        for n,raw in zip(s.global_pool.names,s.global_pool.raw):
            e.global_pool.add(paths.get(n,n),raw if n not in paths and s.global_pool.utf8==e.global_pool.utf8 else None)
        append_style_pool(e.global_pool,s.global_pool,gb)
        for n in s.keys.names:e.keys.add(prefix+n)
        for old,new in m.items():
            t=(old>>16)&255;i=old&65535;nt=(new>>16)&255;ni=new&65535
            flags=e.spec.setdefault(nt,[])
            if len(flags)<=ni:flags.extend([0]*(ni+1-len(flags)))
            assert flags[ni]==0
            flags[ni]=s.spec[t][i]
        for (t,conf),(h,vals) in s.config.items():
            nt=hnames[stype[t]]
            dest=e.config.setdefault((nt,conf),(h,{}))[1]
            for i,v in vals.items():
                new=m[0x7f000000|(t<<16)|i];ni=new&65535
                assert ni not in dest
                dest[ni]=rewrite_entry(v,m,kb,gb,counts)
        merged=e.build();verify=Table(merged)
        assert all(verify.entries[rid]==name for rid,name in before.items())
        assert all(verify.config[(t,c)][1][i]==v for (t,c,i),v in old_values.items())
        assert verify.global_pool.names[:len(old_strings)]==old_strings
        assert verify.global_pool.styles.startswith(old_styles)
        assert verify.keys.names[:len(old_keys)]==old_keys
        assert all(verify.entries[new]==prefix+s.entries[old] for old,new in m.items())
        assert set(verify.entries)==set(before)|set(m.values())
        (outdir/'resources.arsc').write_bytes(merged)
        (outdir/'id-map.json').write_text(json.dumps({hex(k):hex(v) for k,v in m.items()},indent=2))
        (outdir/'pulda-manifest.xml').write_bytes(xml_remap(mz.read('AndroidManifest.xml'),m))
        with zipfile.ZipFile(outdir/'pulda-res.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
            for src,dst in paths.items():
                b=mz.read(src)
                if b[:2]==b'\x03\x00' and U32(b,4)==len(b):b=xml_remap(b,m)
                z.writestr(dst,b)
        report={'host_package':e.package,'module_package':s.package,'host_entries':len(before),
                'module_entries':len(m),'merged_entries':len(verify.entries),
                'host_values_preserved':len(old_values),'id_overlap':0,'prefix':prefix,
                'module_resource_paths':len(paths),'type_mapping':{stype[t]:[t,hnames[stype[t]]] for t in stype},
                'rewrites':dict(counts)}
        (outdir/'pool-report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
if __name__=='__main__':
    import sys
    plan(*sys.argv[1:])
