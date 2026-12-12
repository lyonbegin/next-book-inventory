"""Test an untouched original package independently on the KVM emulator."""
import argparse,json,re,subprocess,time,xml.etree.ElementTree as ET
from pathlib import Path

def adb(*args,timeout=60):
    r=subprocess.run(["adb",*args],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout)
    return r.returncode,r.stdout.strip()

def shell(*args,timeout=60):return adb("shell",*args,timeout=timeout)[1]
def foreground():
    return [l.strip() for l in shell("dumpsys","activity","activities").splitlines()
            if any(x in l for x in ("mResumedActivity","topResumedActivity","ResumedActivity:"))][-5:]
def snapshot(pkg,seconds):
    pid=shell("pidof",pkg)
    fg=foreground()
    _,out=adb("shell","uiautomator","dump","/sdcard/standalone-ui.xml",timeout=35)
    info={"at_seconds":seconds,"pid":pid,"foreground":fg,"ui_dump":out}
    if "dumped" in out.lower():
        raw=shell("cat","/sdcard/standalone-ui.xml")
        try:
            root=ET.fromstring(raw)
            info["ui_packages"]=sorted({n.get("package","") for n in root.iter("node")} - {""})
            info["ui_node_count"]=len(list(root.iter("node")))
            info["ui_resource_ids"]=[v for v in sorted({n.get("resource-id","") for n in root.iter("node")} - {""}) if v.startswith(pkg+":")][:25]
        except ET.ParseError:pass
    print("STANDALONE_SAMPLE",json.dumps(info,ensure_ascii=False),flush=True)
    return info

def advance_test_permissions(pkg):
    """Exercise only the original app's permission next button or OS grant dialog.
    Never accept account terms, purchase, login or other application decisions."""
    _,out=adb("shell","uiautomator","dump","/sdcard/standalone-action.xml",timeout=35)
    if "dumped" not in out.lower():return None
    try:root=ET.fromstring(shell("cat","/sdcard/standalone-action.xml"))
    except ET.ParseError:return None
    for n in root.iter("node"):
        rid=n.get("resource-id","")
        package=n.get("package","")
        allowed=(pkg=="kr.co.millie.millieshelf" and rid==pkg+":id/btn_next" and
                 any("PermissionsActivity" in l for l in foreground()))
        allowed=allowed or (package in ("com.android.permissioncontroller","com.google.android.permissioncontroller","com.android.packageinstaller") and
                  rid.split(":")[-1] in ("id/permission_allow_button","id/permission_allow_foreground_only_button"))
        if not allowed or n.get("enabled")!="true":continue
        coords=re.findall(r"\d+",n.get("bounds",""))
        if len(coords)!=4:continue
        x1,y1,x2,y2=map(int,coords)
        if x2<=x1 or y2<=y1:continue
        shell("input","tap",str((x1+x2)//2),str((y1+y2)//2))
        print("PERMISSION_TEST_ACTION",rid,flush=True)
        return rid
    return None

def main():
    p=argparse.ArgumentParser();p.add_argument("--name",required=True);p.add_argument("--package",required=True);p.add_argument("apks",nargs="+");a=p.parse_args()
    pkg=a.package
    result={"name":a.name,"package":pkg,"install":False,"samples":[]}
    try:
        print("ABI",shell("getprop","ro.product.cpu.abilist"),flush=True)
        print("INITIAL_PACKAGE_PATH",shell("pm","path",pkg),flush=True)
        code,out=adb("install-multiple" if len(a.apks)>1 else "install",*a.apks,timeout=600)
        print("ORIGINAL_INSTALL",code,out,flush=True)
        result["install"]=code==0 and "Success" in out
        if not result["install"]:return 1
        print("INSTALLED_PATHS",shell("pm","path",pkg),flush=True)
        version=[l.strip() for l in shell("dumpsys","package",pkg).splitlines() if "versionName=" in l or "versionCode=" in l]
        print("VERSION",version,flush=True)
        resolved=shell("cmd","package","resolve-activity","--brief","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",pkg)
        launcher=next((l.strip() for l in reversed(resolved.splitlines()) if l.strip().startswith(pkg+"/")),None)
        print("LAUNCHER",launcher,flush=True)
        result["launcher"]=launcher
        if not launcher:raise RuntimeError("No original launcher: "+resolved)
        adb("logcat","-c")
        start=time.monotonic()
        code,out=adb("shell","am","start","-W","-n",launcher,timeout=90)
        print("ORIGINAL_LAUNCH",code,out,flush=True)
        result["launch_output"]=out
        result["permission_actions"]=[]
        for t in (5,20,40,60,90,120):
            time.sleep(max(0,t-(time.monotonic()-start)))
            result["samples"].append(snapshot(pkg,round(time.monotonic()-start,1)))
            if t<90:
                action=advance_test_permissions(pkg)
                if action:result["permission_actions"].append(action)
        return 0
    except Exception as e:
        result["error"]=str(e);return 1
    finally:
        _,crash=adb("logcat","-d","-b","crash",timeout=30)
        print("CRASH_BUFFER",crash[-20000:],flush=True)
        exits=shell("dumpsys","activity","exit-info",pkg)
        print("EXIT_INFO",exits[-20000:],flush=True)
        result["exit_records"]=[l.strip() for l in exits.splitlines() if "reason=" in l or "timestamp=" in l]
        result["crash_markers"]=[l for l in crash.splitlines() if "FATAL EXCEPTION" in l or "Caused by:" in l or "Process:" in l]
        _,log=adb("logcat","-d","-v","brief",timeout=30)
        warnings=[l for l in log.splitlines() if re.search(r"FirebaseApp is not initialized|FATAL EXCEPTION|Google Play services.*(?:missing|unavailable)|GoogleApiAvailability.*(?:missing|unavailable)|Unable to find explicit activity|SSLHandshakeException|UnknownHostException",l,re.I)]
        print("STARTUP_WARNINGS",json.dumps(warnings[-30:],ensure_ascii=False),flush=True)
        result["final_pid"]=shell("pidof",pkg)
        result["final_foreground"]=foreground()
        print("STANDALONE_RESULT",json.dumps(result,ensure_ascii=False),flush=True)

if __name__=="__main__":raise SystemExit(main())
