import sys,subprocess,time,pathlib,io,re,xml.etree.ElementTree as ET
from PIL import Image
p=pathlib.Path('evidence')
pkg='com.kyobo.ebook.common.b2c'
STORE='testmungo.mok.android.ui.activity.main.MainActivity'
EBOOK='com.kyobo.ebook.common.b2c.ui.mainV3.activity.MainV3Activity'
def adb(*a,timeout=12):
 try:
  r=subprocess.run(['adb',*a],capture_output=True,timeout=timeout)
  if r.returncode:print('ADB_ERROR',a,r.stderr.decode(errors='replace')[:200],flush=True)
  return r.stdout
 except subprocess.TimeoutExpired:
  print('ADB_TIMEOUT',a,flush=True);return b''
def tap(x,y):adb('shell','input','tap',str(x),str(y))
def nodeclick(n):
 v=list(map(int,re.findall(r'\d+',n.get('bounds',''))))
 if len(v)!=4 or v[2]<=v[0] or v[3]<=v[1]:return False
 tap((v[0]+v[2])//2,(v[1]+v[3])//2);return True
def shot(i):
 state=adb('shell','dumpsys','activity','activities',timeout=8)
 (p/f'{i:02}-activity.txt').write_bytes(state)
 top=next((l for l in state.decode(errors='replace').splitlines() if 'topResumedActivity=' in l),'')
 raw=adb('exec-out','screencap','-p',timeout=8);im=None
 if raw.startswith(b'\x89PNG'):
  (p/f'{i:02}-screen.png').write_bytes(raw);im=Image.open(io.BytesIO(raw)).convert('RGB')
 path=f'/data/local/tmp/switch-{i}.xml'
 adb('shell','uiautomator','dump',path,timeout=5)
 xml=adb('shell','cat',path,timeout=4);(p/f'{i:02}-ui.xml').write_bytes(xml)
 try:nodes=list(ET.fromstring(xml).iter('node'))
 except ET.ParseError:nodes=[]
 print('SCREEN',i,top,[(n.get('text'),n.get('content-desc')) for n in nodes if n.get('text') or n.get('content-desc')],flush=True)
 return top,nodes,im
def menu_visible(im):
 if im is None:return False
 # Dark menu background, in its expected lower-right corner.
 w,h=im.size
 return all(max(im.getpixel((x,y)))-min(im.getpixel((x,y)))<20 and max(im.getpixel((x,y)))<100 for x,y in [(int(w*.85),int(h*.86)),(int(w*.91),int(h*.86))])
def click_named(nodes,name):
 n=next((n for n in nodes if n.get('text')==name or n.get('content-desc')==name),None)
 return n is not None and nodeclick(n)
def getlogs():return adb('logcat','-d','-s','DUAL_INIT_TRIAL:I','EBOOK_HOST_TRIAL:I','AndroidRuntime:E',timeout=8).decode(errors='replace')
adb('logcat','-c')
logfile=(p/'continuous-log.txt').open('wb')
log=subprocess.Popen(['adb','logcat','-b','all','-v','threadtime'],stdout=logfile,stderr=subprocess.STDOUT)
try:
 out=adb('install','--no-incremental',sys.argv[1],timeout=100);print(out.decode(),flush=True)
 assert b'Success' in out
 q=adb('shell','cmd','package','query-activities','--brief','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER','-p',pkg);(p/'launchers.txt').write_bytes(q);print(q.decode(),flush=True)
 adb('shell','monkey','-p',pkg,'-c','android.intent.category.LAUNCHER','1',timeout=25)
 time.sleep(12)
 phase=0;toggle=False;overlay=False;pid=None
 choices={'계속하기','계속','확인','다음','시작하기','허용','Allow','Continue','OK','Next','건너뛰기','Skip','시작','앱 사용 중에만 허용'}
 for i in range(38):
  top,nodes,im=shot(i)
  crash=adb('logcat','-d','-b','crash',timeout=5)
  if b'FATAL EXCEPTION' in crash and pkg.encode() in crash:raise RuntimeError('APP_CRASH')
  if 'com.android.settings/' in top:
   switches=[n for n in nodes if n.get('checkable')=='true' or n.get('class','').endswith('Switch')]
   if switches:
    if switches[0].get('checked')=='true':overlay=True;adb('shell','input','keyevent','4')
    else:nodeclick(switches[0])
    time.sleep(3);continue
   if overlay:adb('shell','input','keyevent','4');time.sleep(3);continue
   if click_named(nodes,'교보eBook'):time.sleep(3);continue
  perm=next((n for n in nodes if n.get('resource-id','').endswith((':id/permission_allow_button',':id/permission_allow_foreground_only_button'))),None)
  if perm is not None:nodeclick(perm);time.sleep(3);continue
  logs=getlogs();(p/'switch-log.txt').write_text(logs)
  expected=STORE if phase in (0,2) else EBOOK
  if expected in top and 'FLOAT_MENU_ATTACHED '+expected in logs:
   current=adb('shell','pidof',pkg).strip()
   if pid is None:pid=current
   if not current or current!=pid:raise RuntimeError('PROCESS_RESTARTED')
   if phase==2:
    if 'FLOAT_MENU_CLICK '+STORE in logs and 'FLOAT_MENU_CLICK '+EBOOK in logs and im is not None:
     print('ROUNDTRIP_PASS',pid,flush=True);break
   else:
    if not toggle:
     if click_named(nodes,'화면 전환'):
      toggle=True;time.sleep(2);continue
     # Fixed layout is defined in the restored menu source. Pixel fallback only if visible.
     if menu_visible(im):
      tap(int(im.width*.86),int(im.height*.866));toggle=True;time.sleep(2);continue
    else:
     target='교보eBook' if phase==0 else '교보문고'
     if click_named(nodes,target):
      phase+=1;toggle=False;time.sleep(6);continue
     if im is not None and 'FLOAT_MENU_TOGGLED' in logs:
      # The two choices are vertically stacked above toggle, 51dp per row.
      # Use actual display density from emulator configuration.
      d=adb('shell','wm','density').decode()
      m=re.findall(r'(\d+)',d);density=int(m[-1])/160 if m else 2.625
      y=int(im.height*.866-(102 if phase==0 else 153)*density)
      tap(int(im.width*.86),y);phase+=1;toggle=False;time.sleep(6);continue
  n=next((n for n in nodes if (n.get('text') or n.get('content-desc') or '').strip() in choices),None)
  if n is not None:nodeclick(n)
  time.sleep(4)
 else:raise RuntimeError('ROUNDTRIP_NOT_VERIFIED')
finally:
 log.terminate()
 try:log.wait(timeout=5)
 except subprocess.TimeoutExpired:log.kill()
 logfile.close()
 (p/'final-crash.txt').write_bytes(adb('logcat','-d','-b','crash',timeout=5))
 (p/'final-switch-log.txt').write_text(getlogs())

# The existing round-trip is a mandatory gate. Now use real UI clicks on the added option.
NOTEBOOK="com.google.android.apps.labs.language.tailwind"
def top_is(pkgname,nodes_top):
 return pkgname in nodes_top
def wait_foreground(pkgname,start,attempts=8):
 for j in range(attempts):
  top,nodes,im=shot(start+j)
  if top_is(pkgname,top):return top,nodes,im
  time.sleep(3)
 raise RuntimeError("FOREGROUND_NOT_REACHED "+pkgname)
def click_notebook(start):
 top,nodes,im=wait_foreground(STORE,start)
 assert click_named(nodes,"화면 전환"),"Opening actual floating menu failed"
 time.sleep(2)
 top,nodes,im=shot(start+10)
 assert click_named(nodes,"Gemini Notebook"),"Actual Gemini Notebook button not found"
 time.sleep(4)
 return wait_foreground(NOTEBOOK,start+20)
top,nodes,im=click_notebook(100)
pid=adb("shell","pidof",NOTEBOOK).strip()
assert pid,"Notebook process missing"
for i in range(3):
 time.sleep(10)
 top,nodes,im=shot(130+i)
 assert NOTEBOOK in top and adb("shell","pidof",NOTEBOOK).strip()==pid
assert "FLOAT_NOTEBOOK_START_RETURN" in getlogs()
# Press Android Back to return to the original host where supported.
adb("shell","input","keyevent","4")
time.sleep(4)
wait_foreground(STORE,140)
# Prove second selection is possible, not a one-time startup.
click_notebook(160)
adb("shell","input","keyevent","4")
time.sleep(4)
wait_foreground(STORE,200)
crash=adb("logcat","-d","-b","crash",timeout=8)
(p/"notebook-final-crash.txt").write_bytes(crash)
assert b"FATAL EXCEPTION" not in crash
(p/"notebook-final-switch-log.txt").write_text(getlogs())
print("NOTEBOOK_UI_ROUNDTRIP_PASS",flush=True)
