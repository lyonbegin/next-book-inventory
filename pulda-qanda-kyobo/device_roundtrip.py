#!/usr/bin/env python3
"""Install one private candidate and verify real menu clicks on Android 36.
No direct Activity launch except the original launcher. No auth bypass.
Requires Pillow, adb, and an emulator/device. Exits nonzero unless all gates pass.
"""
import argparse, hashlib, io, json, re, subprocess, time
from pathlib import Path
import xml.etree.ElementTree as ET
from PIL import Image

QANDA="com.mathpresso.qanda.mainV2.ui.MainActivity"
PULDA="com.filledu.pulda2.MainActivity"
def adb(*args, timeout=15):
    p=subprocess.run(["adb",*args],capture_output=True,timeout=timeout)
    if p.returncode:
        raise RuntimeError(f"ADB failed {args}: {p.stderr.decode(errors='replace')}")
    return p.stdout
def txt(*args,**kw): return adb(*args,**kw).decode(errors="replace")
def component(line,pkg):
    m=re.search(r"\bu\d+\s+([^/\s]+)/([^\s}]+)",line)
    if not m or m[1]!=pkg: return None
    return pkg+m[2] if m[2].startswith(".") else m[2]
def label(n): return (n.get("text") or n.get("content-desc") or "").strip()
def menu(nodes, name):
    return next((n for n in nodes if label(n)==name and n.get("class")=="android.widget.Button" and n.get("clickable")=="true" and n.get("enabled")=="true"),None)
def tap(n):
    x,y,r,b=map(int,re.findall(r"\d+",n.get("bounds","")))
    if r<=x or b<=y: raise RuntimeError("Invalid bounds")
    adb("shell","input","tap",str((x+r)//2),str((y+b)//2))
def main():
    p=argparse.ArgumentParser()
    p.add_argument("apk",type=Path)
    p.add_argument("--sha256",required=True)
    p.add_argument("--package",default="com.hitel.testpanda")
    p.add_argument("--evidence",type=Path,required=True)
    p.add_argument("--timeout",type=int,default=180)
    a=p.parse_args(); e=a.evidence; e.mkdir(parents=True,exist_ok=False)
    pkg=a.package; count=0; original_pid=None
    def save(n,s): (e/n).write_text(s)
    def check_crash():
        crash=txt("logcat","-d","-b","crash")
        save("crash.txt",crash)
        if re.search(r"Process: "+re.escape(pkg)+r"(?:[:,\s]|$)",crash):
            raise RuntimeError("Candidate crash recorded")
    def snap():
        nonlocal count
        count+=1; tag=f"{count:03d}"
        if txt("get-state",timeout=5).strip()!="device": raise RuntimeError("EMULATOR_DISCONNECTED")
        pid=txt("shell","pidof",pkg,timeout=5).strip()
        state=txt("shell","dumpsys","activity","activities")
        save(tag+"-activities.txt",state)
        top=next((l for l in state.splitlines() if "topResumedActivity=" in l),"")
        png=adb("exec-out","screencap","-p")
        (e/(tag+"-screen.png")).write_bytes(png)
        im=Image.open(io.BytesIO(png)).convert("RGB")
        w,h=im.size
        crop=im.crop((int(w*.05),int(h*.12),int(w*.95),int(h*.68))).resize((100,100))
        dominant=max(k for k,c in crop.getcolors(10000))/10000
        nodes=[]
        try:
            adb("shell","rm","-f","/data/local/tmp/panda-ui.xml")
            adb("shell","uiautomator","dump","--compressed","/data/local/tmp/panda-ui.xml",timeout=12)
            raw=adb("shell","cat","/data/local/tmp/panda-ui.xml")
            (e/(tag+"-ui.xml")).write_bytes(raw)
            nodes=list(ET.fromstring(raw).iter("node"))
        except (RuntimeError,subprocess.TimeoutExpired,ET.ParseError) as exc:
            save(tag+"-ui-error.txt",str(exc))
        check_crash()
        if any("isn't responding" in label(n) or "응답하지 않" in label(n) for n in nodes):
            raise RuntimeError("ANR dialog")
        if original_pid and pid!=original_pid: raise RuntimeError("Process missing or restarted: "+pid)
        print(tag,component(top,pkg),pid,"dominant",dominant,flush=True)
        return component(top,pkg),pid,nodes,dominant
    def stable(target):
        start=time.monotonic(); good=None
        while time.monotonic()-start<a.timeout:
            top,pid,nodes,dominant=snap()
            # Only ordinary OS permission dialog; never click login or alter security controls.
            permission=next((n for n in nodes if n.get("package")=="com.android.permissioncontroller" and n.get("resource-id","").endswith((":id/permission_allow_foreground_only_button",":id/permission_allow_button"))),None)
            if permission is not None: tap(permission); good=None
            elif top==target and pid and dominant<.985 and menu(nodes,"화면 전환") is not None:
                # Menu alone is insufficient. Require visible non-menu content in UI tree.
                labels={label(n) for n in nodes if n.get("package")==pkg}-{ "", "화면 전환","풀다","콴다" }
                if labels:
                    if good is None or good[1]!=pid: good=(time.monotonic(),pid)
                    if time.monotonic()-good[0]>=20:
                        print("VISIBLE_STABLE_PASS",target,pid,sorted(labels),flush=True)
                        return nodes,pid
                else: good=None
            else: good=None
            time.sleep(3)
        raise RuntimeError("MAIN_OR_CONTENT_OR_MENU_NOT_VERIFIED "+target)
    def switch(nodes,title,source):
        tap(menu(nodes,"화면 전환"))
        for _ in range(8):
            time.sleep(2); top,pid,nodes,dominant=snap()
            n=menu(nodes,title)
            if top==source and n is not None:
                tap(n); print("EXACT_FLOATING_MENU_CLICK",title,flush=True); return
        raise RuntimeError("Floating choice not observed "+title)
    try:
        digest=hashlib.file_digest(a.apk.open("rb"),"sha256").hexdigest()
        save("sha256.txt",digest)
        if digest.lower()!=a.sha256.lower(): raise RuntimeError("APK hash mismatch")
        save("device.txt",txt("devices","-l")+txt("shell","getprop","ro.build.version.sdk")+txt("shell","getprop","ro.product.cpu.abilist"))
        if "arm64-v8a" not in txt("shell","getprop","ro.product.cpu.abilist"): raise RuntimeError("ARM64 unsupported")
        adb("logcat","-c")
        result=txt("install","--no-incremental",str(a.apk),timeout=180)
        save("install.txt",result)
        if "Success" not in result: raise RuntimeError("Install failed")
        launcher=txt("shell","cmd","package","query-activities","--brief","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",pkg)
        save("launcher.txt",launcher)
        if not re.search(r"\b1 activit(?:y|ies) found\b",launcher,re.I): raise RuntimeError("Single launcher not confirmed")
        adb("shell","monkey","-p",pkg,"-c","android.intent.category.LAUNCHER","1",timeout=30)
        nodes,original_pid=stable(QANDA)
        switch(nodes,"풀다",QANDA)
        nodes,_=stable(PULDA)
        switch(nodes,"콴다",PULDA)
        nodes,_=stable(QANDA)
        logs=txt("logcat","-d","-s","EBOOK_HOST_TRIAL:I","DUAL_INIT_TRIAL:I","AndroidRuntime:E")
        for event in ("STORE_ATTACH_RETURN","EBOOK_ATTACH_RETURN","STORE_ONCREATE_RETURN","EBOOK_ONCREATE_RETURN"):
            if logs.count(event)!=1: raise RuntimeError("Initialization count not 1: "+event)
        for target in (QANDA,PULDA):
            for event in ("FLOAT_MENU_ATTACHED ","FLOAT_MENU_CLICK ","FLOAT_START_ACTIVITY_RETURN "):
                if event+target not in logs: raise RuntimeError("Missing event "+event+target)
        check_crash()
        save("result.json",json.dumps({"status":"ROUNDTRIP_VERIFIED","pid":original_pid,"sha256":digest,"package":pkg},indent=2))
        print("ROUNDTRIP_VERIFIED",flush=True)
    except Exception as exc:
        save("result.json",json.dumps({"status":"NOT_VERIFIED","error":str(exc)},indent=2))
        raise
    finally:
        for name,args in [("full-log.txt",("logcat","-d","-b","all","-v","threadtime")),("final-activities.txt",("shell","dumpsys","activity","activities"))]:
            try: save(name,txt(*args,timeout=15))
            except Exception as exc: save(name+".error",str(exc))
if __name__=="__main__":main()
