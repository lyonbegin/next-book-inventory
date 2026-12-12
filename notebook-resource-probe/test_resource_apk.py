import subprocess,time,os,json
from pathlib import Path
E=Path('evidence');E.mkdir(exist_ok=True)
PKG='com.google.android.apps.labs.language.tailwind'
def adb(*a,timeout=40):
 p=subprocess.run(['adb',*map(str,a)],capture_output=True,timeout=timeout)
 return p.returncode,p.stdout,p.stderr
def out(*a,timeout=40):return adb(*a,timeout=timeout)[1].decode(errors='replace').strip()
def focus():return [x.strip() for x in out('shell','dumpsys','activity','activities').splitlines() if 'mResumedActivity' in x or 'topResumedActivity' in x]
def test(label,path):
 row={'variant':label,'samples':[],'install':False,'pass':False}
 try:
  r,o,e=adb('install-multiple',*sorted(Path(path).glob('*.apk')),timeout=180)
  row['install_log']=(o+e).decode(errors='replace');row['install']=(r==0 and 'Success' in row['install_log'])
  print('INSTALL',label,row['install_log'],flush=True)
  if not row['install']:return row
  row['parts']=len(out('shell','pm','path',PKG).splitlines());assert row['parts']==3
  adb('logcat','-c')
  r,o,e=adb('shell','am','start','-n',PKG+'/.MainActivityDev',timeout=30)
  row['launch_log']=(o+e).decode(errors='replace'); assert r==0,row['launch_log']
  start=time.monotonic()
  for t in (5,20,40,60):
   time.sleep(max(0,t-(time.monotonic()-start)))
   s={'seconds':t,'pid':out('shell','pidof',PKG),'foreground':focus()}
   row['samples'].append(s);print('SAMPLE',label,s,flush=True)
   r,b,_=adb('exec-out','screencap','-p')
   if r==0 and b.startswith(b'\x89PNG'):(E/f'{label}-{t}.png').write_bytes(b)
  crash=out('logcat','-d','-b','crash')
  row['fatal']=('FATAL EXCEPTION' in crash or 'Fatal signal' in crash)
  row['pass']=all(s['pid'] and any(PKG+'/' in x for x in s['foreground']) for s in row['samples']) and len({s['pid'] for s in row['samples']})==1 and not row['fatal']
 except Exception as e:row['error']=str(e)
 finally:
  (E/f'{label}-logcat.txt').write_text(out('logcat','-d','-v','threadtime'))
  (E/f'{label}-result.json').write_text(json.dumps(row,indent=2))
  if row['install']:adb('uninstall',PKG)
  print('RESULT',label,json.dumps(row),flush=True)
 return row
rows=[test('original','work/original'),test('resource-only','work/signed')]
(E/'summary.json').write_text(json.dumps(rows,indent=2))
raise SystemExit(0 if all(x['pass'] for x in rows) else 1)
