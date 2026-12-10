#!/usr/bin/env python3
import argparse,copy,hashlib,json,re,struct,zipfile
from pathlib import Path
from manifest_tools import parse,make_pool,U32,NIL

def merge(host,store):
 hc,hs,hd,hm,hn=parse(host);sc,ss,sd,sm,sn=parse(store)
 hnodes={p:(t,k,a) for p,t,k,a in hn};snodes={p:(t,k,a) for p,t,k,a in sn}
 def key(tag,a):return (tag,a.get('name') or a.get('authorities'))
 known={key(tag,a) for _,t,tag,a in hn if t==0x102}
 blocks=[];stack=[];added=[]
 app_allowed={'activity','activity-alias','service','receiver','provider','meta-data','property','uses-library'}
 top_allowed={'uses-permission','uses-permission-sdk-23','permission','uses-feature','supports-screens'}
 for pos,(typ,raw) in enumerate(sc):
  if typ==0x102:
   _,tag,a=snodes[pos];stack.append((pos,tag,a))
  elif typ==0x103:
   start,tag,a=stack.pop();parent=stack[-1][1] if stack else None
   take=(parent=='application' and tag in app_allowed) or (parent=='manifest' and tag in top_allowed)
   if take and key(tag,a) not in known:
    blocks.append((parent,start,pos,tag,a));known.add(key(tag,a));added.append({'scope':parent,'tag':tag,'name':a.get('name')})
 def idx(i):
  if i==NIL:return i
  val=ss[i];rid=sm[i] if i<len(sm) else 0
  for j,x in enumerate(hs):
   if x==val and (hm[j] if j<len(hm) else 0)==rid:return j
  j=len(hs);hs.append(val);sd0=sd[i];hd.append(sd0)
  if rid:hm.extend([0]*(j+1-len(hm)));hm[j]=rid
  return j
 def clone(start,end):
  result=[]
  for typ,x in sc[start:end+1]:
   if typ not in (0x102,0x103):result.append(x);continue
   y=bytearray(x)
   for p in (12,16,20):struct.pack_into('<I',y,p,idx(U32(y,p)))
   if typ==0x102:
    st,stride,count=struct.unpack_from('<HHH',y,24)
    for n in range(count):
     p=16+st+n*stride
     for q in (0,4,8):struct.pack_into('<I',y,p+q,idx(U32(y,p+q)))
     if y[p+15]==3:struct.pack_into('<I',y,p+16,idx(U32(y,p+16)))
   result.append(bytes(y))
  return result
 top=[];app=[]
 for parent,start,end,tag,a in blocks:
  (app if parent=='application' else top).extend(clone(start,end))
 app_begin=next(p for p,t,k,a in hn if t==0x102 and k=='application')
 app_end=next(p for p,t,k,a in hn if t==0x103 and k=='application')
 # Replace only the factory value; all other eBook application attributes stay intact.
 factory='kr.reader.unified.ModuleActivityFactory'
 if factory not in hs:
  hs.append(factory);raw=factory.encode('utf-16le');hd.append(struct.pack('<H',len(raw)//2)+raw+b'\0\0')
 fi=hs.index(factory);begin=bytearray(hc[app_begin][1]);st,stride,count=struct.unpack_from('<HHH',begin,24);found=0
 for n in range(count):
  p=16+st+n*stride
  if hs[U32(begin,p+4)]=='appComponentFactory':
   struct.pack_into('<I',begin,p+8,fi);struct.pack_into('<I',begin,p+16,fi);found+=1
 assert found==1
 body=[]
 for pos,(typ,x) in enumerate(hc):
  if pos==app_begin:body.extend(top)
  if pos==app_end:body.extend(app)
  if pos==app_begin:x=bytes(begin)
  if typ==1:x=make_pool(hd)
  if typ==0x180:x=struct.pack('<HHI',0x180,8,8+4*len(hm))+struct.pack('<'+'I'*len(hm),*hm)
  body.append(x)
 raw=b''.join(body);result=struct.pack('<HHI',3,8,8+len(raw))+raw
 parse(result)
 return result,added

p=argparse.ArgumentParser();p.add_argument('--ebook',type=Path,required=True);p.add_argument('--store',type=Path,required=True);p.add_argument('--patched-ebook-dex',type=Path,required=True);p.add_argument('--ebook-dex-name',required=True);p.add_argument('--bridge',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--report',type=Path,required=True);a=p.parse_args()
def sig(n):return re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',n,re.I)
with zipfile.ZipFile(a.ebook) as eb,zipfile.ZipFile(a.store) as st:
 manifest,added=merge(eb.read('AndroidManifest.xml'),st.read('AndroidManifest.xml'))
 store_hash=hashlib.sha256(a.store.read_bytes()).hexdigest();names=set(eb.namelist())
 with zipfile.ZipFile(a.out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as out:
  for i in eb.infolist():
   if sig(i.filename):continue
   data=a.patched_ebook_dex.read_bytes() if i.filename==a.ebook_dex_name else manifest if i.filename=='AndroidManifest.xml' else eb.read(i)
   out.writestr(copy.copy(i),data)
  assert 'classes7.dex' not in names;out.write(a.bridge,'classes7.dex')
  out.write(a.store,'assets/modules/store/base.apk',compress_type=zipfile.ZIP_STORED)
  out.writestr('assets/modules/store/parts.tsv','base.apk\t'+store_hash+'\n')
  native=[]
  for n in st.namelist():
   if re.fullmatch(r'lib/[^/]+/[^/]+\.so',n):
    if n in names:continue
    out.writestr(n,st.read(n),compress_type=zipfile.ZIP_STORED);native.append(n)
with zipfile.ZipFile(a.ebook) as eb,zipfile.ZipFile(a.out) as out:
 unchanged=[n for n in eb.namelist() if not sig(n) and n not in (a.ebook_dex_name,'AndroidManifest.xml')]
 assert all(eb.read(n)==out.read(n) for n in unchanged)
 assert eb.read('resources.arsc')==out.read('resources.arsc') and out.testzip() is None
a.report.write_text(json.dumps({'outer_package':'com.kyobo.ebook.common.b2c','ebook_resources_byte_identical':True,'ebook_payloads_changed':['AndroidManifest.xml',a.ebook_dex_name],'bridge_dex':'classes7.dex','embedded_store_sha256':store_hash,'manifest_nodes_added':added,'native_added':native},indent=2))
