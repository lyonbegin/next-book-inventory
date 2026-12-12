import subprocess,time,pathlib,sys,re,xml.etree.ElementTree as ET,json
e=pathlib.Path("evidence");e.mkdir(exist_ok=True)
pkg="com.kyobo.ebook.common.b2c";probe="kr.reader.unified.NotebookProbeActivity"
store="testmungo.mok.android.ui.activity.main.MainActivity";ebook="com.kyobo.ebook.common.b2c.ui.mainV3.activity.MainV3Activity"
seq=0
def adb(*a,timeout=25,check=True):
 p=subprocess.run(["adb",*a],capture_output=True,timeout=timeout)
 if check and p.returncode:raise RuntimeError(str(a)+" "+p.stderr.decode(errors="replace"))
 return p.stdout
def snap(label):
 global seq;seq+=1
 stem=e/f"{seq:02}-{label}"
 a=adb("shell","dumpsys","activity","activities").decode(errors="replace")
 stem.with_suffix(".txt").write_text(a)
 pic=adb("exec-out","screencap","-p",check=False)
 if pic.startswith(b"\x89PNG"):stem.with_suffix(".png").write_bytes(pic)
 return next((line for line in a.splitlines() if "mResumedActivity" in line or "topResumedActivity=" in line),"")
def nodes():
 adb("shell","rm","-f","/data/local/tmp/probe.xml",check=False)
 result=adb("shell","uiautomator","dump","--compressed","/data/local/tmp/probe.xml",timeout=15,check=False)
 xml=adb("shell","cat","/data/local/tmp/probe.xml",check=False)
 if not xml:print("UI_DUMP_EMPTY",result.decode(errors="replace"),flush=True)
 (e/f"{seq:02}-ui.xml").write_bytes(xml)
 try:return list(ET.fromstring(xml).iter("node"))
 except ET.ParseError:return []
def click(text,tree=None):
 for n in nodes() if tree is None else tree:
  if text.casefold() in tuple((n.get(k) or "").strip().casefold() for k in ("text","content-desc")):
   b=list(map(int,re.findall(r"\d+",n.get("bounds",""))))
   if len(b)==4 and b[2]>b[0] and b[3]>b[1]:
    adb("shell","input","tap",str((b[0]+b[2])//2),str((b[1]+b[3])//2));return True
 return False
def logs():return adb("logcat","-d","-v","threadtime").decode(errors="replace")
def wait(target,label,seconds=150):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  a=snap(label)
  if target in a:return a
  tree=nodes()
  print("FOREGROUND",a,"VISIBLE",[(n.get("text"),n.get("content-desc"),n.get("bounds")) for n in tree if n.get("text") or n.get("content-desc")],flush=True)
  acted=False
  if "AppDrawOverlaySettingsActivity" in a:
   if click("OFF",tree):time.sleep(1);continue
   if any((n.get("text") or "").casefold()=="on" or n.get("checked")=="true" for n in tree):
    adb("shell","input","keyevent","4");time.sleep(2);continue
  for name in ["Allow","허용","앱 사용 중에만 허용","While using the app","확인","OK","계속하기","건너뛰기","다음","시작하기","앱 시작하기","동의하고 시작하기","권한 허용","동의","계속","동의 및 계속","확인 및 시작하기"]:
   if click(name,tree):acted=True;break
  if not acted and "PermissionActivity" in a:
   size=adb("shell","wm","size").decode(); dims=re.findall(r"([0-9]+)x([0-9]+)",size)
   w,h=map(int,dims[-1]) if dims else (720,1280);adb("shell","input","swipe",str(w//2),str(int(h*.83)),str(w//2),str(int(h*.30)),"450")
  time.sleep(2)
 raise RuntimeError("foreground missing "+target)
def choose(name):
 end=time.monotonic()+25
 while time.monotonic()<end:
  if click(name):return
  click("화면 전환");time.sleep(2)
 raise RuntimeError("menu choice missing "+name)
try:
 adb("logcat","-c")
 print(adb("install","--no-incremental",sys.argv[1],timeout=120).decode(),flush=True)
 assert not adb("shell","pm","path","com.google.android.apps.labs.language.tailwind",check=False).strip(),"external Notebook must not be installed"
 print("NO_EXTERNAL_NOTEBOOK_PACKAGE",flush=True)
 launch=adb("shell","am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER","-n",pkg+"/testmungo.mok.android.ui.activity.intro.IntroActivity",timeout=30).decode(errors="replace")
 print("LAUNCH",launch,flush=True)
 assert "Error:" not in launch,launch
 wait(store,"store");choose("교보eBook");wait(ebook,"ebook");choose("교보문고");wait(store,"store-return")
 print("PAIR_MENU_ROUNDTRIP_PASS",flush=True)
 hostpid=adb("shell","pidof",pkg).strip();assert hostpid
 choose("노트북 진단");wait(probe,"probe")
 end=time.monotonic()+65
 while time.monotonic()<end:
  l=logs();(e/"continuous-log.txt").write_text(l)
  if "ISOLATION_PROBE_PASS" in l:break
  if "PROBE_FAIL" in l:raise RuntimeError("Notebook isolation probe failed")
  time.sleep(2)
 else:raise RuntimeError("probe timed out")
 remote=adb("shell","pidof",pkg+":notebookprobe").strip()
 assert remote and remote!=hostpid
 for mark in ["PROCESS_ISOLATED","DEX_RESOLUTION_OK","NATIVE_PATH_RESOLUTION_OK","RESOURCE_ASSET_READ_OK"]:assert mark in l,mark
 snap("probe-pass");assert click("교보 화면으로 돌아가기")
 wait(store,"store-after-probe")
 assert adb("shell","pidof",pkg).strip()==hostpid,"host restarted"
 print("ISOLATION_AND_RETURN_PASS",flush=True)
 (e/"result.json").write_text(json.dumps({"pair_roundtrip":True,"isolated_probe":True,"host_unchanged_pid":True,"actual_notebook_feature_execution":False},indent=2))
finally:
 (e/"continuous-log.txt").write_text(logs())
 (e/"crash.txt").write_bytes(adb("logcat","-d","-b","crash",check=False))
