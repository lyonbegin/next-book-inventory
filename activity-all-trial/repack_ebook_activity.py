import sys,zipfile,copy,re,pathlib
src,directory,out=sys.argv[1:]
dex=pathlib.Path(directory)
replaced={p.name for p in dex.glob('classes*.dex')}
assert replaced=={'classes.dex','classes3.dex','classes4.dex','classes5.dex'},replaced
with zipfile.ZipFile(src) as z,zipfile.ZipFile(out,'w') as w:
 for entry in z.infolist():
  if re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',entry.filename,re.I):continue
  w.writestr(copy.copy(entry),(dex/entry.filename).read_bytes() if entry.filename in replaced else z.read(entry))
with zipfile.ZipFile(src) as z,zipfile.ZipFile(out) as w:
 assert all(z.read(n)==w.read(n) for n in w.namelist() if n not in replaced)
 assert w.testzip() is None
