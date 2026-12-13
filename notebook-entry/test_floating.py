#!/usr/bin/env python3
"""Exercise real in-app menu taps on a native ARM64 test device."""
import json, re, time, sys, subprocess, pathlib, xml.etree.ElementTree as ET
OUT=pathlib.Path("evidence/floating");OUT.mkdir(parents=True,exist_ok=True)
HOST="com.kyobo.ebook.common.b2c"
NOTE="com.google.android.apps.labs.language.tailwind.MainActivityDev"
TARGETS={"notebook":("테스트 노트북",NOTE),"ebook":("교보eBook","com.kyobo.ebook.common.b2c.ui.mainV3.activity.MainV3Activity"),"store":("교보문고","testmungo.mok.android.ui.activity.main.MainActivity")}
def adb(*args,timeout=20):
    return subprocess.run(["adb",*args],capture_output=True,timeout=timeout).stdout
def state():
    s=adb("shell","dumpsys","activity","activities").decode(errors="replace")
    matches=re.findall(r"(?:topResumedActivity|mResumedActivity)[:=]\s*ActivityRecord\{[^\n]*?\s([\w.]+)/([\w.$]+)",s)
    if not matches:return ""
    pkg,cls=matches[-1]
    return pkg+"/"+(pkg+cls if cls.startswith(".") else cls)
def xml():
    adb("shell","uiautomator","dump","/sdcard/reader_switch.xml",timeout=12)
    x=adb("shell","cat","/sdcard/reader_switch.xml")
    return x,ET.fromstring(x)
def node(root,label):
    for el in root.iter("node"):
        if (el.get("content-desc")==label or el.get("text")==label) and el.get("enabled")=="true":
            b=re.findall(r"\d+",el.get("bounds",""))
            if len(b)==4:
                x1,y1,x2,y2=map(int,b)
                if x2>x1 and y2>y1:return ((x1+x2)//2,(y1+y2)//2)
    return None
def locate(label,filename,attempts=4):
    for i in range(attempts):
        try:
            buf,tree=xml();(OUT/(filename+".xml")).write_bytes(buf)
            found=node(tree,label)
            if found:return found,tree
        except Exception as e: print("UI_DUMP_RETRY",str(e),flush=True)
        time.sleep(1)
    return None,None
def screenshot(filename):
    data=adb("exec-out","screencap","-p")
    if data.startswith(b"\x89PNG"):(OUT/(filename+".png")).write_bytes(data)
def start_notebook():
    s=adb("shell","am","start","-W","-n",HOST+"/"+NOTE,timeout=30)
    print(s.decode(errors="replace"),flush=True);time.sleep(4)
def transition(index,expected_source,dest):
    label,expected=TARGETS[dest]
    name=f"{index:02d}-{expected_source}-to-{dest}"
    before=state()
    rec={"source":expected_source,"destination":dest,"before":before}
    try:
        pt,tree=locate("화면 전환",name+"-closed")
        if not pt:raise RuntimeError("floating toggle absent: "+before)
        screenshot(name+"-closed")
        adb("shell","input","tap",str(pt[0]),str(pt[1]));time.sleep(1)
        pt,tree=locate(label,name+"-open")
        if not pt:raise RuntimeError("destination missing in opened menu")
        rec["all_choices_visible"]=all(node(tree,x[0]) for x in TARGETS.values())
        screenshot(name+"-open")
        adb("shell","input","tap",str(pt[0]),str(pt[1]))
        for i in range(10):
            time.sleep(1);after=state()
            if after==HOST+"/"+expected:break
        rec["after"]=after
        rec["target_reached"]=after==HOST+"/"+expected
        pt,_=locate("화면 전환",name+"-after",attempts=2)
        rec["destination_menu_visible"]=pt is not None
        screenshot(name+"-after")
    except Exception as e:rec["error"]=str(e)
    rec["pass"]=bool(rec.get("target_reached") and rec.get("destination_menu_visible") and rec.get("all_choices_visible"))
    print("FLOAT_TRANSITION",json.dumps(rec,ensure_ascii=False),flush=True)
    return rec
results=[]
for route in [["notebook","ebook","store","notebook"],["notebook","store","ebook","notebook"]]:
    start_notebook()
    for a,b in zip(route,route[1:]):
        rec=transition(len(results)+1,a,b);results.append(rec)
        if not rec["pass"]:break
(OUT/"transitions.json").write_text(json.dumps(results,ensure_ascii=False,indent=2))
(OUT/"logcat.txt").write_bytes(adb("logcat","-d","-v","threadtime",timeout=30))
(OUT/"crash.txt").write_bytes(adb("logcat","-d","-b","crash"))
sys.exit(0 if len(results)==6 and all(r["pass"] for r in results) else 1)
