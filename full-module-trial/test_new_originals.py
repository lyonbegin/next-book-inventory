"""Unmodified original APK startup test; no logins or protection changes."""
import hashlib, json, pathlib, re, subprocess, time, zipfile
from pathlib import Path
E=Path("evidence"); E.mkdir(exist_ok=True)
APPS={"library":("kr.co.kyobobook.KEL",{"base.apk","split_config.arm64_v8a.apk","split_config.ko.apk","split_config.xxhdpi.apk"}),"notebook":("com.google.android.apps.labs.language.tailwind",{"base.apk","split_config.arm64_v8a.apk","split_config.xxhdpi.apk"})}
def adb(*args,timeout=60):
    p=subprocess.run(["adb",*map(str,args)],capture_output=True,timeout=timeout)
    return p.returncode,p.stdout,p.stderr
def out(*args,timeout=60):
    r,d,e=adb(*args,timeout=timeout)
    return d.decode(errors="replace").strip()
def focus():
    return [x.strip() for x in out("shell","dumpsys","activity","activities").splitlines() if "mResumedActivity" in x or "topResumedActivity" in x]
def test(name,pkg,expected):
    row={"app":name,"package":pkg,"install":False,"pass":False,"samples":[]}
    try:
        d=Path("input")/name;d.mkdir(exist_ok=True)
        with zipfile.ZipFile("input/"+name+".zip") as z:
            assert z.testzip() is None and set(z.namelist())==expected
            for n in sorted(expected):
                b=z.read(n);(d/n).write_bytes(b)
                print("INPUT_PART",name,n,hashlib.sha256(b).hexdigest(),flush=True)
        if out("shell","pm","path",pkg):raise RuntimeError("Test package already installed")
        code,stdout,stderr=adb("install-multiple",*[d/n for n in sorted(expected)],timeout=180)
        row["install_log"]=(stdout+stderr).decode(errors="replace")
        row["install"]=code==0 and "Success" in row["install_log"]
        print("INSTALL",name,row["install_log"],flush=True)
        if not row["install"]:return row
        paths=out("shell","pm","path",pkg).splitlines()
        row["installed_parts"]=len(paths)
        if len(paths)!=len(expected):raise RuntimeError("Missing installed split")
        launcher=out("shell","cmd","package","resolve-activity","--brief","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",pkg)
        component=next((l.strip() for l in launcher.splitlines() if l.strip().startswith(pkg+"/")),None)
        row["launcher"]=component
        if not component:raise RuntimeError("No launcher")
        adb("logcat","-c")
        code,stdout,stderr=adb("shell","am","start","-W","-n",component,timeout=80)
        row["launch_log"]=(stdout+stderr).decode(errors="replace")
        print("LAUNCH",name,row["launch_log"],flush=True)
        start=time.monotonic()
        for t in (5,20,40,60):
            time.sleep(max(0,t-(time.monotonic()-start)))
            item={"seconds":t,"pid":out("shell","pidof",pkg),"foreground":focus()}
            row["samples"].append(item);print("SAMPLE",name,json.dumps(item,ensure_ascii=False),flush=True)
            ret,im,_=adb("exec-out","screencap","-p")
            if ret==0 and im.startswith(b"\x89PNG"):(E/(name+"-"+str(t)+".png")).write_bytes(im)
        crash=out("logcat","-d","-b","crash")
        row["crash_markers"]=[l for l in crash.splitlines() if "FATAL EXCEPTION" in l or "Caused by:" in l or "Process:" in l]
        row["pass"]=bool(row["samples"][-1]["pid"] and any(pkg+"/" in x for x in row["samples"][-1]["foreground"]) and not row["crash_markers"])
    except Exception as exc:row["error"]=str(exc)
    finally:
        (E/(name+"-logcat.txt")).write_text(out("logcat","-d","-v","threadtime"),encoding="utf-8")
        (E/(name+"-result.json")).write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding="utf-8")
        print("ORIGINAL_RESULT",json.dumps(row,ensure_ascii=False),flush=True)
        if row["install"]:adb("uninstall",pkg)
    return row
rows=[test(n,p,e) for n,(p,e) in APPS.items()]
(E/"summary.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2))
raise SystemExit(0 if all(x["pass"] for x in rows) else 1)
