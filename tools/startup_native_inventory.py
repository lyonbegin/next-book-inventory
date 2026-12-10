#!/usr/bin/env python3
import argparse,hashlib,json,pathlib,re,subprocess,tempfile,zipfile
p=argparse.ArgumentParser();p.add_argument('--apk',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
rows=[]
with zipfile.ZipFile(a.apk) as z,tempfile.TemporaryDirectory() as tmp:
 for n in z.namelist():
  if not re.fullmatch(r'lib/[^/]+/[^/]+\.so',n):continue
  b=z.read(n);f=pathlib.Path(tmp)/'native.so';f.write_bytes(b)
  d=subprocess.run(['readelf','-dW',str(f)],capture_output=True,text=True,check=True).stdout
  s=subprocess.run(['readelf','--dyn-syms','-W',str(f)],capture_output=True,text=True,check=True).stdout
  j=sorted(set(re.findall(r'\b(?:JNI_OnLoad|JNI_OnUnload|Java_[A-Za-z0-9_]+)\b',s)))
  rows.append({'apk_entry':n,'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b),'needed':re.findall(r'\(NEEDED\).*?\[(.*?)\]',d),'soname':re.findall(r'\(SONAME\).*?\[(.*?)\]',d),'exported_jni_names':j,'dynamic_registration_not_resolved':True})
a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(rows,indent=2));print('native ELF entries:',len(rows),'JNI symbols:',sum(len(r['exported_jni_names']) for r in rows))
