import sys, subprocess, time, pathlib, re, json, io, xml.etree.ElementTree as ET
from PIL import Image
apk,pkg=sys.argv[1:]
p=pathlib.Path('evidence'); p.mkdir(exist_ok=True)
trace=[]
def record(s):
 print(s,flush=True)
 trace.append(s)
 (p/'trace.txt').write_text('\n'.join(trace)+'\n')
def adb(*args,timeout=12):
 try:
  r=subprocess.run(['adb','-s','emulator-5554',*args],capture_output=True,timeout=timeout)
  if r.returncode: record('ADB_ERROR '+str(args)+' '+r.stderr.decode(errors='replace')[:500])
  return r.stdout
 except subprocess.TimeoutExpired:
  record('ADB_TIMEOUT '+str(args)); return b''
def snapshot(i):
 label=f'{i:02d}'
 state=adb('shell','dumpsys','activity','activities',timeout=8)
 (p/(label+'-activity.txt')).write_bytes(state)
 top=next((l.strip() for l in state.decode(errors='replace').splitlines() if 'topResumedActivity=' in l),'')
 raw=adb('exec-out','screencap','-p',timeout=10)
 im=None
 if raw.startswith(b'\x89PNG'):
  (p/(label+'-screen.png')).write_bytes(raw)
  im=Image.open(io.BytesIO(raw)).convert('RGB')
  colors=im.crop((0,int(im.height*.08),im.width,int(im.height*.94))).resize((160,300))
  pixels=list(colors.getdata())
  nonwhite=sum(min(px)<235 for px in pixels)/len(pixels)
  chromatic=sum(max(px)-min(px)>25 for px in pixels)/len(pixels)
  record(f'PIXELS {label} nonwhite={nonwhite:.4f} chromatic={chromatic:.4f}')
 else: record('NO_SCREEN '+label)
 path='/data/local/tmp/render-'+label+'.xml'
 adb('shell','uiautomator','dump',path,timeout=8)
 raw=adb('shell','cat',path,timeout=5)
 (p/(label+'-ui.xml')).write_bytes(raw)
 try: nodes=list(ET.fromstring(raw).iter('node'))
 except ET.ParseError: nodes=[]
 record('SCREEN '+label+' '+top+' '+str([(n.get('text'),n.get('content-desc'),n.get('resource-id')) for n in nodes if n.get('text') or n.get('content-desc')])[:5000])
 return top,nodes,im
def tap(n):
 v=list(map(int,re.findall(r'\d+',n.get('bounds',''))))
 if len(v)!=4 or v[2]<=v[0] or v[3]<=v[1]: return False
 record('CLICK '+str(n.attrib))
 adb('shell','input','tap',str((v[0]+v[2])//2),str((v[1]+v[3])//2),timeout=8)
 return True
def onboarding_button(im):
 if im is None:return False
 # A visible broad purple onboarding button from the previous exact screen, never tap a blank page.
 y=int(im.height*.917)
 xs=[int(im.width*f) for f in (.18,.28,.38,.62,.72,.82)]
 def purple(rgb):r,g,b=rgb;return b>r+10 and r>g-25 and b>g+25 and 20<g<150
 return sum(purple(im.getpixel((x,y))) for x in xs)>=5
log=None
try:
 record(adb('devices','-l').decode())
 adb('logcat','-c')
 with (p/'continuous-log.txt').open('wb') as f:
  log=subprocess.Popen(['adb','-s','emulator-5554','logcat','-b','all','-v','threadtime'],stdout=f,stderr=subprocess.STDOUT)
  out=adb('install','--no-incremental',apk,timeout=90)
  record('INSTALL '+out.decode())
  if b'Success' not in out:raise RuntimeError('INSTALL_FAILED')
  launcher=adb('shell','cmd','package','query-activities','--brief','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER','-p',pkg)
  record('LAUNCHERS '+launcher.decode())
  (p/'launchers.txt').write_bytes(launcher)
  record('LAUNCH '+adb('shell','monkey','-p',pkg,'-c','android.intent.category.LAUNCHER','1',timeout=25).decode())
  time.sleep(12)
  choices={'계속하기','계속','확인','다음','시작하기','허용','앱 사용 중에만 허용','사용 중에만 허용','Allow','While using the app','Continue','OK','Next','Get started','확인 및 계속','건너뛰기','Skip','시작','쇼핑 시작하기','테스트 문고 시작하기'}
  overlay=False; empty=0; known=0
  for i in range(28):
   top,nodes,im=snapshot(i)
   if not top and im is None:
    empty+=1
    if empty>=2:raise RuntimeError('ADB_UNRESPONSIVE')
   else:empty=0
   crash=adb('logcat','-d','-b','crash','-v','threadtime',timeout=5)
   (p/'latest-crash.txt').write_bytes(crash)
   if b'FATAL EXCEPTION' in crash and pkg.encode() in crash:raise RuntimeError('APP_CRASH')
   if 'com.android.settings/' in top:
    switches=[n for n in nodes if n.get('checkable')=='true' or n.get('class','').endswith('Switch')]
    if switches:
     sw=switches[0]
     if sw.get('checked')=='true':overlay=True;adb('shell','input','keyevent','4')
     else:tap(sw)
     time.sleep(3);continue
    if overlay:adb('shell','input','keyevent','4');time.sleep(3);continue
    node=next((n for n in nodes if n.get('text') in ('교보eBook','테스트 문고','테스트문고','교보문고')),None)
    if node is not None:tap(node);time.sleep(3);continue
   perm=next((n for n in nodes if n.get('resource-id','').endswith((':id/permission_allow_foreground_only_button',':id/permission_allow_button'))),None)
   if perm is not None:tap(perm);time.sleep(3);continue
   n=next((n for n in nodes if (n.get('text') or n.get('content-desc') or '').strip() in choices),None)
   if n is not None and tap(n):time.sleep(3);continue
   if 'MainActivity' in top and onboarding_button(im):
    record('VISIBLE_ONBOARDING_BUTTON_FALLBACK')
    adb('shell','input','tap',str(im.width//2),str(int(im.height*.917)),timeout=8)
    time.sleep(4);continue
   if 'MainActivity' in top and im is not None:
    # Require visible application home labels, not just a resumed activity.
    labels=' '.join((n.get('text') or '')+' '+(n.get('content-desc') or '') for n in nodes)
    markers=[s for s in ('검색','장바구니','베스트','마이','홈','카테고리') if s in labels]
    if len(markers)>=2:
     known+=1;record('HOME_MARKERS '+str(markers))
     if known>=3:
      record('HOME_RENDER_CONFIRMED');break
    else:known=0
   time.sleep(4)
  else:raise RuntimeError('HOME_NOT_VERIFIED')
finally:
 if log is not None:
  log.terminate()
  try:log.wait(timeout=5)
  except subprocess.TimeoutExpired:log.kill()
 (p/'final-activities.txt').write_bytes(adb('shell','dumpsys','activity','activities',timeout=6))
 (p/'final-crash.txt').write_bytes(adb('logcat','-d','-b','crash',timeout=6))
