#!/usr/bin/env python3
import copy,re,sys,zipfile
from pathlib import Path
src,rebuilt,out=map(Path,sys.argv[1:])
def sig(n):return re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',n,re.I)
with zipfile.ZipFile(src) as a,zipfile.ZipFile(out,'w') as b:
 names=set(a.namelist())
 for i in a.infolist():
  if sig(i.filename):continue
  replacement=rebuilt/i.filename
  b.writestr(copy.copy(i),replacement.read_bytes() if replacement.exists() else a.read(i))
 for replacement in sorted(rebuilt.glob('classes*.dex')):
  if replacement.name not in names:b.write(replacement,replacement.name)
with zipfile.ZipFile(out) as z:assert z.testzip() is None
