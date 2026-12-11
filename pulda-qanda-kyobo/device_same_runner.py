#!/usr/bin/env python3
"""Unauthenticated real-device gate. No fake login, no direct module launch."""
import argparse, hashlib, json, re, subprocess, time
from pathlib import Path
import xml.etree.ElementTree as ET
from PIL import Image

QANDA = "com.mathpresso."
PULDA = "com.filledu.pulda2."
def main():
    p=argparse.ArgumentParser()
    p.add_argument("apk",type=Path); p.add_argument("--sha256",required=True)
    p.add_argument("--package",default="com.mathpresso.qanda")
    p.add_argument("--evidence",type=Path,required=True)
    p.add_argument("--timeout",type=int,default=120)
    a=p.parse_args(); e=a.evidence; e.mkdir(parents=True,exist_ok=True)
    pkg=a.package; seq=0; result={"sha256":None,"install":"NOT_RUN","qanda":"NOT_RUN","pulda":"NOT_RUN","return":"NOT_RUN","login":"NOT_TESTED","status":"NOT_VERIFIED"}
    def adb(*args,timeout=30,ok=True):
        r=subprocess.run(["adb",*args],capture_output=True,timeout=timeout)
        if ok and r.returncode: raise RuntimeError("adb "+str(args)+": "+r.stderr.decode(errors="replace"))
        return r.stdout
    def txt(*args,**kw): return adb(*args,**kw).decode(errors="replace")
    def save(n,s): (e/n).write_text(s)
    def crash():
        s=txt("logcat","-d","-b","crash")
        save("crash.txt",s)
        if re.search(r"Process: "+re.escape(pkg)+r"(?:[:,\s]|$)",s):raise RuntimeError("APP_CRASH; see crash.txt")
    def label(n):return (n.get("text") or n.get("content-desc") or "").strip()
    def button(nodes,name):
        return next((n for n in nodes if label(n)==name and n.get("clickable")=="true" and n.get("enabled")=="true"),None)
    def tap(n):
        b=list(map(int,re.findall(r"\d+",n.get("bounds",""))))
        if len(b)!=4 or b[2]<=b[0] or b[3]<=b[1]:raise RuntimeError("INVALID_BOUNDS")
        adb("shell","input","tap",str((b[0]+b[2])//2),str((b[1]+b[3])//2))
    def snapshot():
        nonlocal seq
        seq+=1; stem=f"{seq:03d}"
        s=txt("shell","dumpsys","activity","activities")
        save(stem+"-activity.txt",s); top=""
        for line in s.splitlines():
            if "topResumedActivity=" not in line and "mResumedActivity:" not in line: continue
            m=re.search(r"\bu\d+\s+([^/\s]+)/([^\s}]+)",line)
            if m and m[1]==pkg:
                top=pkg+m[2] if m[2].startswith(".") else m[2];break
        raw=adb("exec-out","screencap","-p"); f=e/(stem+".png");f.write_bytes(raw)
        with Image.open(f) as im:
            w,h=im.size;crop=im.convert("RGB").crop((int(w*.05),int(h*.12),int(w*.95),int(h*.68))).resize((100,100))
            dominant=max(n for n,c in crop.getcolors(10000))/10000
        nodes=[]
        try:
            adb("shell","rm","-f","/data/local/tmp/panda.xml")
            adb("shell","uiautomator","dump","/data/local/tmp/panda.xml",timeout=20)
            raw=adb("shell","cat","/data/local/tmp/panda.xml");(e/(stem+".xml")).write_bytes(raw)
            nodes=list(ET.fromstring(raw).iter("node"))
        except Exception as exc:save(stem+"-ui-error.txt",str(exc))
        crash()
        if any("isn't responding" in label(n) or "응답하지 않" in label(n) for n in nodes):raise RuntimeError("ANR_DIALOG")
        return top,nodes,dominant
    def stable(prefix):
        deadline=time.monotonic()+a.timeout; good=None
        while time.monotonic()<deadline:
            top,nodes,dominant=snapshot()
            permission=next((n for n in nodes if n.get("package")=="com.android.permissioncontroller" and n.get("resource-id","").endswith((":id/permission_allow_foreground_only_button",":id/permission_allow_button"))),None)
            if permission is not None:tap(permission);good=None;continue
            labels={label(n) for n in nodes if n.get("package")==pkg}-{ "","화면 전환","풀다","콴다" }
            # Require actual nonblank app content, not just a menu overlay.
            if top.startswith(prefix) and button(nodes,"화면 전환") is not None and dominant<.985 and labels:
                if good is None or good[0]!=top:good=(top,time.monotonic())
                elif time.monotonic()-good[1]>=10:return top,nodes
            else:good=None
            time.sleep(3)
        raise RuntimeError("APP_CONTENT_OR_MENU_NOT_VERIFIED "+prefix)
    def switch(nodes,title):
        tap(button(nodes,"화면 전환"))
        for _ in range(6):
            time.sleep(2);_,nodes,_=snapshot();n=button(nodes,title)
            if n is not None:tap(n);return
        raise RuntimeError("MENU_CHOICE_MISSING "+title)
    try:
        result["sha256"]=hashlib.file_digest(a.apk.open("rb"),"sha256").hexdigest()
        if result["sha256"]!=a.sha256.lower():raise RuntimeError("APK_HASH_MISMATCH")
        save("device.txt",txt("devices","-l")+txt("shell","getprop","ro.build.version.sdk")+txt("shell","getprop","ro.product.cpu.abilist"))
        if "arm64-v8a" not in txt("shell","getprop","ro.product.cpu.abilist"):raise RuntimeError("ARM64_ABI_UNAVAILABLE")
        adb("logcat","-c")
        r=subprocess.run(["adb","install","--no-incremental",str(a.apk)],capture_output=True,timeout=240)
        install=(r.stdout+r.stderr).decode(errors="replace");save("install.txt",install)
        if r.returncode or "Success" not in install:result["install"]="FAIL";raise RuntimeError("INSTALL_FAILED; see install.txt")
        result["install"]="PASS"
        adb("shell","monkey","-p",pkg,"-c","android.intent.category.LAUNCHER","1",timeout=30)
        top,nodes=stable(QANDA);result["qanda"]="PASS";result["qanda_activity"]=top
        switch(nodes,"풀다")
        top,nodes=stable(PULDA);result["pulda"]="PASS";result["pulda_activity"]=top
        switch(nodes,"콴다")
        top,nodes=stable(QANDA);result["return"]="PASS";result["return_activity"]=top
        crash();result["status"]="UNAUTHENTICATED_ROUNDTRIP_PASS"
    except Exception as exc:
        result["error"]=str(exc);raise
    finally:
        save("result.json",json.dumps(result,ensure_ascii=False,indent=2))
        for n,args in [("logcat.txt",("logcat","-d","-b","all","-v","threadtime")),("final-activities.txt",("shell","dumpsys","activity","activities"))]:
            try:save(n,txt(*args,timeout=25))
            except Exception as exc:save(n+".error",str(exc))
if __name__=="__main__":main()
