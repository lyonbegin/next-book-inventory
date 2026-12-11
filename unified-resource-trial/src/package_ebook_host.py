#!/usr/bin/env python3
import argparse,copy,hashlib,json,re,struct,zipfile
from pathlib import Path
from manifest_tools import parse,make_pool,U32,NIL
from single_launcher import fix as fix_launcher

def merge(host,store):
 hc,hs,hd,hm,hn=parse(host);sc,ss,sd,sm,sn=parse(store)
 snodes={p:(t,k,a) for p,t,k,a in sn}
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
  j=len(hs);hs.append(val);hd.append(sd[i])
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
 for parent,start,end,tag,a in blocks:(app if parent=='application' else top).extend(clone(start,end))
 app_begin=next(p for p,t,k,a in hn if t==0x102 and k=='application')
 app_end=next(p for p,t,k,a in hn if t==0x103 and k=='application')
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
 result,launcher_report=fix_launcher(result)
 print(launcher_report)
 return result,added

p=argparse.ArgumentParser();p.add_argument('--ebook',type=Path,required=True);p.add_argument('--store',type=Path,required=True);p.add_argument('--store-input',type=Path,required=True);p.add_argument('--pool',type=Path,required=True);p.add_argument('--patched-ebook-dex',type=Path,required=True);p.add_argument('--ebook-dex-name',required=True);p.add_argument('--bridge',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--report',type=Path,required=True);a=p.parse_args()
def sig(n):return re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',n,re.I)
def sha(b):return hashlib.sha256(b).hexdigest()
with zipfile.ZipFile(a.ebook) as eb,zipfile.ZipFile(a.store) as code,zipfile.ZipFile(a.store_input) as st:
 manifest,added=merge(eb.read('AndroidManifest.xml'),code.read('AndroidManifest.xml'))
 store_hash=sha(a.store.read_bytes());names=set(eb.namelist())
 ebook_assets={n:eb.read(n) for n in eb.namelist() if n.startswith('assets/') and not n.endswith('/')}
 store_assets={n:st.read(n) for n in st.namelist() if n.startswith('assets/') and not n.endswith('/')}
 asset_added=[];asset_identical=[];asset_conflicts=[]
 for n,data in sorted(store_assets.items()):
  if n not in ebook_assets:asset_added.append(n)
  elif ebook_assets[n]==data:asset_identical.append(n)
  else:asset_conflicts.append({'path':n,'ebook_sha256':sha(ebook_assets[n]),'store_sha256':sha(data),'resolution':'ebook outer preserved; store ModuleContext reads embedded store copy'})
 # WebView file:///android_asset bypasses ModuleContext, so mirror every non-conflicting
 # store asset at the outer APK path. Never overwrite a differing eBook asset.
 with zipfile.ZipFile(a.out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as out:
  for i in eb.infolist():
   if sig(i.filename):continue
   data=a.patched_ebook_dex.read_bytes() if i.filename==a.ebook_dex_name else manifest if i.filename=='AndroidManifest.xml' else (a.pool/'resources.arsc').read_bytes() if i.filename=='resources.arsc' else eb.read(i)
   out.writestr(copy.copy(i),data)
  assert 'classes7.dex' not in names;out.write(a.bridge,'classes7.dex')
  out.write(a.store,'assets/modules/store/base.apk',compress_type=zipfile.ZIP_STORED)
  out.writestr('assets/modules/store/parts.tsv','base.apk\t'+store_hash+'\n')
  for n in asset_added:out.writestr(copy.copy(st.getinfo(n)),store_assets[n])
  for row in asset_conflicts:
   n=row['path'];assert n=='assets/FingerPush.properties',n
   out.writestr('assets/ks_store_FingerPush.properties',store_assets[n])
   row['resolution']='both in host assets; store uses ks_store_FingerPush.properties'
  with zipfile.ZipFile(a.pool/'store-res.zip') as r:
   for n in r.namelist():
    assert n not in names
    out.writestr(n,r.read(n))
  native=[]
  for n in st.namelist():
   if re.fullmatch(r'lib/[^/]+/[^/]+\.so',n):
    if n in names:continue
    out.writestr(n,st.read(n),compress_type=zipfile.ZIP_STORED);native.append(n)
with zipfile.ZipFile(a.ebook) as eb,zipfile.ZipFile(a.out) as out:
 unchanged=[n for n in eb.namelist() if not sig(n) and n not in (a.ebook_dex_name,'AndroidManifest.xml','resources.arsc')]
 assert all(eb.read(n)==out.read(n) for n in unchanged)
 assert out.read('resources.arsc')==(a.pool/'resources.arsc').read_bytes() and out.testzip() is None
 assert all(out.read(n)==store_assets[n] for n in asset_added)
 assert out.read('assets/html/permission_aos.html')==store_assets['assets/html/permission_aos.html']
 # Validate the actual WebView entry's direct local dependency closure. The shared
 # CSS bundle contains selectors for unrelated server pages whose optional images
 # are not present even in the unmodified Store APK.
 missing=[]
 import posixpath
 n='assets/html/permission_aos.html'
 text=store_assets[n].decode('utf-8','ignore')
 refs=re.findall(r'''(?:src|href)=["']([^"'#?]+)|url\(["']?([^"')?#]+)''',text,re.I)
 for pair in refs:
  ref=next((x for x in pair if x), '')
  if not ref or ref.startswith(('http:','https:','data:','//')):continue
  target=posixpath.normpath(posixpath.join(posixpath.dirname(n),ref))
  if target not in store_assets:missing.append({'from':n,'reference':ref,'target':target})
 assert not missing,missing
a.report.write_text(json.dumps({'outer_package':'com.kyobo.ebook.common.b2c','single_unified_resource_table':True,'ebook_original_entries_preserved':True,'ebook_payloads_changed':['AndroidManifest.xml',a.ebook_dex_name],'bridge_dex':'classes7.dex','embedded_store_sha256':store_hash,'manifest_nodes_added':added,'native_added':native,'store_assets_total':len(store_assets),'store_assets_mirrored':asset_added,'store_assets_identical_shared':asset_identical,'store_asset_conflicts':asset_conflicts,'webview_entry_verified':'assets/html/permission_aos.html','html_dependency_missing':missing},indent=2))
