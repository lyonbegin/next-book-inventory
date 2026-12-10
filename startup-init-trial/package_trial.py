#!/usr/bin/env python3
import argparse,copy,hashlib,json,pathlib,re,zipfile
p=argparse.ArgumentParser();p.add_argument('--store',type=pathlib.Path,required=True);p.add_argument('--ebook',type=pathlib.Path,required=True);p.add_argument('--patched',type=pathlib.Path,required=True);p.add_argument('--dex-name',required=True);p.add_argument('--bridge',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--report',type=pathlib.Path,required=True);a=p.parse_args()
def signature(n):return re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',n,re.I)
with zipfile.ZipFile(a.store) as src,zipfile.ZipFile(a.out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as out:
 names=src.namelist();assert len(set(names))==len(names)
 assert a.dex_name in names and 'classes3.dex' not in names
 for item in src.infolist():
  n=item.filename
  if signature(n):continue
  out.writestr(copy.copy(item),a.patched.read_bytes() if n==a.dex_name else src.read(item))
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
 unchanged=[n for n in src.namelist() if not signature(n) and n!=a.dex_name]
 assert all(src.read(n)==out.read(n) for n in unchanged)
 assert out.testzip() is None
 a.report.write_text(json.dumps({'unchanged_entries':len(unchanged),'resources_and_manifest_identical':all(src.read(n)==out.read(n) for n in ('resources.arsc','AndroidManifest.xml')),'modified_entry':a.dex_name,'added_entries':['classes3.dex','assets/modules/ebook/base.apk','assets/modules/ebook/parts.tsv']+added_native,'native_machine_code_unchanged':True},indent=2))
