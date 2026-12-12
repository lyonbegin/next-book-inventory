"""Asset-only startup diagnostic. Preserve all executable and manifest payloads."""
import hashlib,io,json,os,re,shutil,subprocess,tempfile,zipfile
from pathlib import Path
root=Path(__file__).resolve().parent
prefix='assets/NotebookLM_prod.assets/'
logos=json.loads((root/'brand_assets.json').read_text())
inp=Path('input'); work=Path('work'); evidence=Path('evidence')
for d in (work/'original',work/'unsigned',evidence):d.mkdir(parents=True,exist_ok=True)
magick=shutil.which('magick') or shutil.which('convert')
assert magick,'ImageMagick required'
def sha(b):return hashlib.sha256(b).hexdigest()
def signentry(n):return bool(re.match(r'^META-INF/(MANIFEST\.MF|[^/]+\.(SF|RSA|DSA|EC))$',n,re.I))
def transform(name,data):
 if name in logos:return logos[name].encode()
 rel=name.removeprefix(prefix)
 if not name.startswith(prefix):return data
 # Identity of real sign-in and external providers must remain accurate.
 if rel.startswith('assets/') or rel in ('google_drive_brand.svg','youtube_brand.svg'):return data
 if rel.endswith('.svg') and '_badge_' in rel:
  colors={'333537':'FFE36A','C4C7C5':'21112E','F0F4F9':'21112E','444746':'FFE36A'}
  new=re.sub(r'#([0-9A-Fa-f]{6})',lambda m:'#'+colors.get(m.group(1).upper(),m.group(1)),data.decode())
  import xml.etree.ElementTree as ET
  ET.fromstring(new)
  return new.encode()
 ext=Path(name).suffix.lower()
 if ext not in ('.png','.jpeg','.jpg','.gif'):return data
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/('input'+ext); q=Path(td)/('output'+ext); p.write_bytes(data)
  args=[magick,str(p)]
  if ext=='.gif':args+=['-coalesce']
  args+=['-channel','RGB','-negate','-sigmoidal-contrast','9x50%','+channel','-modulate','100,160,100','-channel','RGB','-posterize','8','+channel']
  if ext in ('.jpg','.jpeg'):args+=['-quality','90']
  if ext=='.gif':args+=['-layers','Optimize']
  subprocess.run(args+[str(q)],check=True,capture_output=True)
  identify=([magick,'identify'] if Path(magick).name=='magick' else ['identify'])
  def check(path):return subprocess.check_output(identify+['-format','%W %H %T\n',str(path)])
  assert check(p)==check(q),name
  return q.read_bytes()
changes=[]
with zipfile.ZipFile(inp/'notebook.zip') as z:
 assert z.testzip() is None
 assert set(z.namelist())=={'base.apk','split_config.arm64_v8a.apk','split_config.xxhdpi.apk'}
 for name in z.namelist():(work/'original'/name).write_bytes(z.read(name))
for p in (work/'original').glob('*.apk'):
 dest=work/'unsigned'/p.name
 if p.name!='base.apk':
  shutil.copyfile(p,dest);continue
 with zipfile.ZipFile(p) as a,zipfile.ZipFile(dest,'w') as b:
  for info in a.infolist():
   if signentry(info.filename):continue
   old=a.read(info);new=transform(info.filename,old)
   if new!=old:changes.append({'path':info.filename,'before':sha(old),'after':sha(new)})
   b.writestr(info,new)
 with zipfile.ZipFile(dest) as b:assert b.testzip() is None
assert len(changes)==44,len(changes)
def compare(old,new):
 with zipfile.ZipFile(old) as a,zipfile.ZipFile(new) as b:
  keys={n for n in a.namelist() if not signentry(n)}
  assert keys=={n for n in b.namelist() if not signentry(n)}
  diff=[n for n in sorted(keys) if a.read(n)!=b.read(n)]
  assert all(n.startswith(prefix) for n in diff),diff
  assert not any(n.endswith(('.so','.dex')) or n=='AndroidManifest.xml' or n=='resources.arsc' for n in diff)
  return {'changed':diff,'unchanged':len(keys)-len(diff),'so':{n:sha(a.read(n)) for n in keys if n.endswith('.so')}}
report={'images_changed':len(changes),'change_list':changes,'parts':{p.name:compare(p,work/'unsigned'/p.name) for p in (work/'original').glob('*.apk')}}
(evidence/'resource_diff.json').write_text(json.dumps(report,indent=2))
print('ASSET_CHANGED',len(changes),'SO_DEX_MANIFEST_UNCHANGED',flush=True)
