import sys,zipfile,hashlib,json,re,io
from pathlib import Path
from manifest_tools import parse
src,output,dex,report=map(Path,sys.argv[1:])
def sig(n):return bool(re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',n,re.I))
with zipfile.ZipFile(src) as a,zipfile.ZipFile(output,'w') as b:
 assert 'classes7.dex' in a.namelist()
 for i in a.infolist():
  if not sig(i.filename):b.writestr(i,dex.read_bytes() if i.filename=='classes7.dex' else a.read(i))
with zipfile.ZipFile(src) as a,zipfile.ZipFile(output) as b:
 names={n for n in a.namelist() if not sig(n)}
 assert names==set(b.namelist())
 changed=[n for n in sorted(names) if a.read(n)!=b.read(n)]
 assert changed==['classes7.dex'],changed
 assert b.testzip() is None
 out={'changed_payloads':changed,'unchanged_payloads':len(names)-1,'manifest_sha256':hashlib.sha256(b.read('AndroidManifest.xml')).hexdigest(),'resource_sha256':hashlib.sha256(b.read('resources.arsc')).hexdigest(),'embedded_store_sha256':hashlib.sha256(b.read('assets/modules/store/base.apk')).hexdigest()}
 report.write_text(json.dumps(out,indent=2));print(out)
