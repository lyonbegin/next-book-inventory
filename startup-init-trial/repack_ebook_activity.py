import sys,zipfile,copy,re,pathlib
src,dex,hilt,out=sys.argv[1:]
with zipfile.ZipFile(src) as z, zipfile.ZipFile(out,'w') as w:
 for entry in z.infolist():
  if re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',entry.filename,re.I):continue
  w.writestr(copy.copy(entry),pathlib.Path(dex).read_bytes() if entry.filename=='classes4.dex' else pathlib.Path(hilt).read_bytes() if entry.filename=='classes5.dex' else z.read(entry))
with zipfile.ZipFile(src) as z,zipfile.ZipFile(out) as w:
 assert all(z.read(n)==w.read(n) for n in w.namelist() if n not in ('classes4.dex','classes5.dex'))
 assert w.testzip() is None
