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
  # Empty spans must point at an actual END record; AAPT2 rejects 0xffffffff offsets.
  style_offsets=list(self.style_offsets);styles=self.styles
  if 0xffffffff in style_offsets:
   empty=len(styles)
   styles+=struct.pack('<III',0xffffffff,0xffffffff,0xffffffff)
   style_offsets=[empty if o==0xffffffff else o for o in style_offsets]
  data=pad(b''.join(self.raw));start=28+4*(n+len(style_offsets));styleoff=start+len(data) if style_offsets else 0
  body=struct.pack('<'+'I'*(n+len(style_offsets)),*(offsets+style_offsets))+data+styles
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
    assert x[9] in (0,1) and th+4*cnt==U32(x,16)
    conf=x[20:th];key=(tid,conf);assert key not in self.config
    vals={}
    for j in range(cnt):
     if x[9]==1:i,o=U16(x,th+4*j),4*U16(x,th+4*j+2)
     else:i,o=j,U32(x,th+4*j)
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
    hh=bytearray(h);hh[8]=tid;hh[9]=0;W(hh,12,len(offsets));W(hh,16,len(hh)+4*len(offsets));W(hh,4,len(hh)+4*len(offsets)+len(payload))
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
def combine_split_tables(parts):
 """Join same-package resource tables before assigning new IDs.
 Parts: (Table, source-specific resource-path mapping), base first.
 Preserve IDs/configurations; remap only local string/key pool indexes.
 No APK or executable code is produced by this function.
 """
 base,base_paths=parts[0]
 # Base path map can be empty; preserve base indexes and raw encodings.
 if base_paths:
  raise ValueError('Base path map must be empty')
 key_index={n:i for i,n in enumerate(base.keys.names)}
 for src,path_map in parts[1:]:
  if src.package!=base.package:raise ValueError(('split package mismatch',src.package,base.package))
  for t,sflags in src.spec.items():
   name=src.types.names[t-1]
   if t in base.spec:
    if base.types.names[t-1]!=name:raise ValueError(('type mismatch',t,name))
   else:
    while len(base.types.names)<t:base.types.add('?'+str(len(base.types.names)+1))
    old=base.types.names[t-1]
    if old!=name:
     if not old.startswith('?'):raise ValueError(('type slot mismatch',t,old,name))
     base.types.names[t-1]=name;base.types.raw[t-1]=encode(name,base.types.utf8)
   flags=base.spec.setdefault(t,[])
   flags.extend([0]*max(0,len(sflags)-len(flags)))
   for i,f in enumerate(sflags):flags[i]|=f
  key_map={}
  for i,n in enumerate(src.keys.names):
   if n not in key_index:
    key_index[n]=len(base.keys.names);base.keys.add(n)
   key_map[i]=key_index[n]
  gb=len(base.global_pool.names)
  if src.global_pool.styles:
   styles=bytearray(src.global_pool.styles);patched=set()
   for off in src.global_pool.style_offsets:
    if off==0xffffffff:continue
    q=off
    while True:
     if q+4>len(styles):raise ValueError('truncated style span')
     name=U32(styles,q)
     if name==0xffffffff:break
     if q+12>len(styles):raise ValueError('truncated style span')
     if q not in patched:
      if name>=len(src.global_pool.names):raise ValueError('invalid style name')
      W(styles,q,name+gb);patched.add(q)
     q+=12
   offset=len(base.global_pool.styles)
   base.global_pool.style_offsets.extend([0xffffffff]*(gb-len(base.global_pool.style_offsets)))
   base.global_pool.style_offsets.extend(o+offset if o!=0xffffffff else o for o in src.global_pool.style_offsets)
   base.global_pool.styles+=bytes(styles)
  for n,raw in zip(src.global_pool.names,src.global_pool.raw):
   base.global_pool.add(path_map.get(n,n),raw if n not in path_map and src.global_pool.utf8==base.global_pool.utf8 else None)
  for rid,name in src.entries.items():
   old=base.entries.setdefault(rid,name)
   if old!=name:raise ValueError(('split ID conflict',hex(rid),old,name))
  for (t,conf),(h,vals) in src.config.items():
   dst=base.config.setdefault((t,conf),(h,{}))[1]
   for i,raw in vals.items():
    v=bytearray(raw);W(v,4,key_map[U32(v,4)])
    def val(p):
     if v[p+3]==3:W(v,p+4,U32(v,p+4)+gb)
    if U16(v,2)&1:
     for j in range(U32(v,12)):val(U16(v,0)+j*12+4)
    else:val(U16(v,0))
    if i in dst:
     # Equivalent simple strings can have different pool indices; compare text.
     a=dst[i]
     if a==v:continue
     if not U16(v,2)&1 and not U16(a,2)&1 and v[U16(v,0)+3]==a[U16(a,0)+3]==3:
      if base.global_pool.names[U32(v,U16(v,0)+4)]==base.global_pool.names[U32(a,U16(a,0)+4)]:continue
     raise ValueError(('split configuration conflict',hex(0x7f000000|t<<16|i)))
    dst[i]=bytes(v)
 return base

def resource_inventory(archives):
 """Read base and configuration split metadata; isolate each split's paths."""
 tables=[];files={}
 for j,z in enumerate(archives):
  names={n for n in z.namelist() if n.startswith('res/') and not n.endswith('/')}
  paths={}
  for n in sorted(names):
   dest=n
   if j:
    parent,_,leaf=n.rpartition('/')
    dest=parent+'/split'+str(j)+'_'+leaf
    if dest in files:raise ValueError(('resource path conflict',dest))
    paths[n]=dest
   files[dest]=(z,n)
  if 'resources.arsc' in z.namelist():
   tables.append((Table(z.read('resources.arsc')),paths))
 if not tables:raise ValueError('no resource table')
 return combine_split_tables(tables),files

def module_archives(stack, source, splits):
 """Open a base APK plus explicit splits, or a complete configuration XAPK."""
 import shutil,tempfile
 outer=stack.enter_context(zipfile.ZipFile(source))
 if Path(source).suffix.lower()!='.xapk':
  return [outer]+[stack.enter_context(zipfile.ZipFile(p)) for p in splits]
 if splits:raise ValueError('Use an XAPK or a base APK with --split, not both')
 base=[];configs=[]
 for entry in sorted(outer.infolist(),key=lambda item:item.filename):
  if not entry.filename.lower().endswith('.apk'):continue
  # Do not extract paths supplied by an archive. ZIP members need seekable storage.
  f=stack.enter_context(tempfile.TemporaryFile())
  with outer.open(entry) as stream:shutil.copyfileobj(stream,f,1024*1024)
  part=stack.enter_context(zipfile.ZipFile(f))
  part.filename=entry.filename
  if 'AndroidManifest.xml' not in part.namelist():raise ValueError(entry.filename)
  (base if 'classes.dex' in part.namelist() else configs).append(part)
 if len(base)!=1 or 'resources.arsc' not in base[0].namelist():
  raise ValueError('Expected one code-bearing base APK and configuration splits')
 return base+configs

def plan(host,store,outdir,prefix='ks_store_',probe_name=None,splits=()):
 import re
 if not re.fullmatch(r'[a-z][a-z0-9_]*_',prefix):
  raise ValueError('Invalid resource namespace prefix')
 outdir=Path(outdir);outdir.mkdir(parents=True,exist_ok=True)
 from contextlib import ExitStack
 with ExitStack() as stack:
  ez=stack.enter_context(zipfile.ZipFile(host))
  archives=module_archives(stack,store,splits);sz=archives[0]
  e=Table(ez.read('resources.arsc'));s,source_files=resource_inventory(archives)
  hnames={e.types.names[t-1]:t for t in e.spec};stype={t:s.types.names[t-1] for t in s.spec}
  for name in sorted(set(stype.values())-set(hnames)):
   # The host type pool can contain unused placeholder names; reuse the exact matching slot.
   slots=[i+1 for i,n in enumerate(e.types.names) if n==name and i+1 not in e.spec]
   if slots:tid=slots[0]
   else:
    tid=len(e.types.names)+1;assert tid<256;e.types.add(name)
   hnames[name]=tid
  # Allocate after every existing host entry, including previously merged modules.
  # Preserve the original store mapping where its 0x1000 offset remains free.
  offsets={t:(0x1000 if prefix=='ks_store_' else max(0x1000,len(e.spec.get(hnames[stype[t]],[])),len(s.spec[t]))) for t in s.spec}
  assert all(offsets[t]+len(s.spec[t])<=0x10000 for t in s.spec),'Resource type capacity exceeded'
  m={rid:0x7f000000|(hnames[stype[(rid>>16)&255]]<<16)|((rid&65535)+offsets[(rid>>16)&255]) for rid in s.entries}
  assert len(set(m.values()))==len(m) and not set(m.values())&e.entries.keys() and not set(m.values())&s.entries.keys()
  before=dict(e.entries);host_raw={(t,conf,i):v for (t,conf),(_,vals) in e.config.items() for i,v in vals.items()};host_globals=list(e.global_pool.names);host_styles=e.global_pool.styles;host_keys=list(e.keys.names)
  paths={n:n.rpartition('/')[0]+'/'+prefix+n.rpartition('/')[2] for n in source_files}
  assert len(set(paths.values()))==len(paths) and not set(paths.values())&set(ez.namelist())
  assert not s.keys.styles,'Styled resource key pool unsupported'
  gb=len(e.global_pool.names);kb=len(e.keys.names);counts=collections.Counter()
  if s.global_pool.styles:
   # Style span names refer to the global string pool and need the same offset.
   styles=bytearray(s.global_pool.styles);patched=set()
   for offset in s.global_pool.style_offsets:
    if offset==0xffffffff:continue
    q=offset
    while True:
     assert q+4<=len(styles),'Truncated style span'
     name=U32(styles,q)
     if name==0xffffffff:break
     assert q+12<=len(styles)
     if q not in patched:
      assert name<len(s.global_pool.names)
      W(styles,q,name+gb);patched.add(q)
     q+=12
   base=len(e.global_pool.styles)
   e.global_pool.style_offsets.extend([0xffffffff]*(gb-len(e.global_pool.style_offsets)))
   e.global_pool.style_offsets.extend(o+base if o!=0xffffffff else o for o in s.global_pool.style_offsets)
   e.global_pool.styles+=bytes(styles)
  for n,raw in zip(s.global_pool.names,s.global_pool.raw):
   e.global_pool.add(paths.get(n,n),raw if n not in paths and s.global_pool.utf8==e.global_pool.utf8 else None)
  assert not set(prefix+n for n in s.keys.names)&set(e.keys.names),'Resource namespace already present'
  for n in s.keys.names:e.keys.add(prefix+n)
  for rid,new in m.items():
   t=(rid>>16)&255;i=rid&65535;nt=(new>>16)&255;ni=new&65535
   flags=e.spec.setdefault(nt,[])
   if len(flags)<=ni:flags.extend([0]*(ni+1-len(flags)))
   assert flags[ni]==0;flags[ni]=s.spec[t][i]
  for (t,conf),(h,vals) in s.config.items():
   nt=hnames[stype[t]]
   dest=e.config.setdefault((nt,conf),(h,{}))[1]
   for i,v in vals.items():
    nr=m[0x7f000000|(t<<16)|i];ni=nr&65535
    assert ni not in dest;dest[ni]=rewrite_entry(v,m,kb,gb,counts)
  merged=e.build();verify=Table(merged)
  assert all(verify.entries[rid]==n for rid,n in before.items())
  assert all(verify.config[(t,conf)][1][i]==v for (t,conf,i),v in host_raw.items())
  assert verify.global_pool.names[:len(host_globals)]==host_globals and verify.global_pool.styles[:len(host_styles)]==host_styles
  assert verify.keys.names[:len(host_keys)]==host_keys
  assert all(verify.entries[new]==prefix+s.entries[rid] for rid,new in m.items())
  assert set(verify.entries)==set(before)|set(m.values())
  (outdir/'resources.arsc').write_bytes(merged)
  (outdir/'id-map.json').write_text(json.dumps({hex(k):hex(v) for k,v in m.items()},indent=2))
  # Both manifest and binary XML attributes use the same explicit mapping.
  (outdir/'store-manifest.xml').write_bytes(xml_remap(sz.read('AndroidManifest.xml'),m))
  with zipfile.ZipFile(outdir/'store-res.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
   for src,dst in paths.items():
    source_zip,source_name=source_files[src];b=source_zip.read(source_name)
    if b[:2]==b'\x03\x00' and U32(b,4)==len(b):b=xml_remap(b,m)
    z.writestr(dst,b)
  if probe_name is None and prefix=='ks_store_':probe_name='callgate_usim_not_exist'
  probe=next(m[rid] for rid,n in s.entries.items() if n==probe_name) if probe_name else next(iter(m.values()))
  report={'host_package':verify.package,'host_entries':len(before),'host_config_values_byte_identical':len(host_raw),'store_entries':len(m),'merged_entries':len(verify.entries),'id_overlap':0,'store_old_ids_reused':0,'store_paths':len(paths),'probe_id':hex(probe),'type_mapping':{stype[t]:[t,hnames[stype[t]]] for t in stype},'rewrites':counts}
  report['parts']=[{'name':Path(z.filename).name,'table':'resources.arsc' in z.namelist()} for z in archives]
  (outdir/'pool-report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':
 import sys
 p=argparse.ArgumentParser()
 p.add_argument('host');p.add_argument('module');p.add_argument('output')
 p.add_argument('--prefix',default='ks_store_')
 p.add_argument('--probe')
 p.add_argument('--split',action='append',default=[],help='Configuration split APK (repeat for each split)')
 a=p.parse_args()
 plan(a.host,a.module,a.output,a.prefix,a.probe,a.split)
