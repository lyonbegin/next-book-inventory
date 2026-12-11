"""The nested APK carries code/native and Java metadata only; Android resources are installed in host."""
import copy,re,sys,zipfile
from pathlib import Path
src,rebuilt,pool,out=map(Path,sys.argv[1:])
def sig(n):return re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',n,re.I)
with zipfile.ZipFile(src) as a,zipfile.ZipFile(out,'w') as b:
 names=set(a.namelist())
 for i in a.infolist():
  n=i.filename
  if sig(n) or n=='resources.arsc' or n.startswith(('res/','assets/')):continue
  replacement=rebuilt/n
  data=(pool/'store-manifest.xml').read_bytes() if n=='AndroidManifest.xml' else replacement.read_bytes() if replacement.exists() else a.read(i)
  b.writestr(copy.copy(i),data)
 for replacement in sorted(rebuilt.glob('classes*.dex')):
  if replacement.name not in names:b.write(replacement,replacement.name)
with zipfile.ZipFile(out) as z:
 assert z.testzip() is None
 assert 'resources.arsc' not in z.namelist() and not any(n.startswith(('res/','assets/')) for n in z.namelist())
