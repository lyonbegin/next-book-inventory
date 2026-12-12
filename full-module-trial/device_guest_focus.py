#!/usr/bin/env python3
"""Read-only UI smoke test of an already-built, user-supplied trial APK."""
import argparse
import hashlib
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = "com.kyobo.ebook.common.b2c"
ROUTES = {
    "교보문고": "testmungo.mok.android.",
    "교보eBook": "com.kyobo.ebook.",
    "윌라": "kr.co.influential.",
}

def retains_pid(initial, current):
    """pidof can return multiple PIDs as helpers start. Track the original cohort."""
    return not set(initial.split()).isdisjoint(current.split())

def bounds_center(value):
    points = list(map(int, re.findall(r"-?\d+", value)))
    if len(points) != 4 or points[2] <= points[0] or points[3] <= points[1]:
        raise ValueError("invalid UI bounds")
    return ((points[0]+points[2])//2, (points[1]+points[3])//2)

def exit_records(raw):
    records=[line.strip() for line in raw.splitlines() if re.search(r"\bam_(?:proc_died|kill|crash)\b",line) and PACKAGE in line]
    for block in re.split(r"ApplicationExitInfo #\d+:", raw)[1:]:
        stamp=re.search(r"(?m)^\s*timestamp=.*?pid=\d+.*$",block)
        reason=re.search(r"(?m)^\s*process=.*?reason=.*$",block)
        if stamp and reason:
            records.append(stamp.group(0).strip()+" | "+reason.group(0).strip())
    return set(records)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--apk", type=Path, required=True)
    p.add_argument("--adb", default="adb")
    p.add_argument("--serial")
    p.add_argument("--expected-sha256", required=True)
    p.add_argument("--install-timeout", type=int, default=600)
    p.add_argument("--out", type=Path, default=Path("reader-trial-evidence"))
    p.add_argument("--timeout", type=int, default=45)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base = [args.adb] + (["-s", args.serial] if args.serial else [])
    results = {"apk": args.apk.name, "routes": [], "pass": False}
    with args.apk.open("rb") as f:
        results["sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
    if results["sha256"] != args.expected_sha256.lower():
        raise SystemExit("Incorrect candidate SHA-256")
    def adb(*argv, check=True, timeout=120):
        proc = subprocess.run(base+list(argv), capture_output=True, timeout=timeout)
        if check and proc.returncode:
            raise RuntimeError(proc.stderr.decode(errors="replace") or proc.stdout.decode(errors="replace"))
        return proc.stdout
    def capture_exit_info():
        sdk=int(adb("shell","getprop","ro.build.version.sdk").decode().strip())
        if sdk>=30:
            return adb("shell","dumpsys","activity","exit-info",PACKAGE,check=False).decode(errors="replace")
        events=adb("logcat","-d","-b","events","-v","threadtime",check=False).decode(errors="replace")
        return "\n".join(line for line in events.splitlines() if PACKAGE in line and re.search(r"\bam_(?:proc_died|kill|crash)\b",line))
    def find_clickable(nodes, label):
        candidates=[]
        for node in nodes:
            if label not in ((node.get("text") or "").strip(),(node.get("content-desc") or "").strip()):
                continue
            bounds=node.get("bounds","")
            try:
                xy=bounds_center(bounds)
            except ValueError:
                print("UI_BOUNDS_REJECTED",label,repr(bounds),flush=True)
                continue
            if node.get("enabled")=="false":
                continue
            candidates.append((node.get("clickable")=="true",xy,bounds))
        if not candidates:return None
        candidates.sort(key=lambda c:c[0],reverse=True)
        return candidates[0][1]
    def tap(label):
        deadline = time.monotonic()+args.timeout
        while time.monotonic()<deadline:
            try:
                adb("shell","uiautomator","dump","/sdcard/reader_trial_ui.xml",timeout=15)
                root = ET.fromstring(adb("shell","cat","/sdcard/reader_trial_ui.xml"))
                target=find_clickable(list(root.iter("node")),label)
                if target:
                    x,y=target
                    adb("shell","input","tap",str(x),str(y))
                    print("UI_CLICK",label,x,y,flush=True)
                    return
            except (RuntimeError, ValueError, ET.ParseError, subprocess.TimeoutExpired):
                pass
            time.sleep(1)
        raise RuntimeError("UI element not available: "+label)
    def foreground():
        raw = adb("shell","dumpsys","activity","activities").decode(errors="replace")
        for line in raw.splitlines():
            if "mResumedActivity" in line or "topResumedActivity" in line:
                match = re.search(r"([\w.]+)/([\w.$]+)", line)
                if match:
                    pkg, activity = match.groups()
                    if activity.startswith("."):
                        activity = pkg+activity
                    return pkg, activity
        return "", ""
    def wait_route(prefix):
        deadline = time.monotonic()+args.timeout
        last = ("","")
        while time.monotonic()<deadline:
            last = foreground()
            if last[0]==PACKAGE and last[1].startswith(prefix):
                time.sleep(3)
                if foreground()==last:
                    return last
            time.sleep(1)
        raise RuntimeError("route did not stabilize: "+repr(last))
    def ui_state():
        adb("shell","uiautomator","dump","/sdcard/reader_trial_ui.xml",timeout=25)
        raw=adb("shell","cat","/sdcard/reader_trial_ui.xml").decode(errors="replace")
        root=ET.fromstring(raw)
        labels={v for node in root.iter("node") for v in (node.get("text"),node.get("content-desc")) if v}
        return labels,raw
    MAIN = {
        "교보문고": "testmungo.mok.android.ui.activity.main.MainActivity",
        "교보eBook": "com.kyobo.ebook.common.b2c.ui.mainV3.activity.MainV3Activity",
        "윌라": "kr.co.influential.youngkangapp.scene.activity.MainActivity",
    }
    def startup_status():
        raw=adb("logcat","-d","-s","ReaderStartup:I","DUAL_INIT_TRIAL:I",check=False,timeout=15).decode(errors="replace")
        lines=[line for line in raw.splitlines() if any(k in line for k in
               ("HOST_APPLICATIONS_READY","GUEST_INIT_BEGIN","GUEST_APPLICATION_READY",
                "GUEST_INIT_READY","GUEST_INIT_FAILED","GUEST_INIT_LOST","STARTUP_VERDICT",
                "HOST_MENU_READY","MENU_BLOCKED_INITIALIZATION_INCOMPLETE","FLOAT_MENU_ATTACHED"))]
        verdicts=[line for line in lines if "STARTUP_VERDICT " in line]
        first_menu=next((i for i,line in enumerate(lines) if "FLOAT_MENU_ATTACHED" in line),None)
        ready=next((i for i,line in enumerate(lines) if "HOST_MENU_READY" in line),None)
        status={"verdict":verdicts[-1] if verdicts else None,
                "menu_ready":ready is not None,
                "menu_before_ready":first_menu is not None and (ready is None or first_menu<ready),
                "events":lines[-30:]}
        return status
    def snapshot(name):
        (args.out/(name+".png")).write_bytes(adb("exec-out","screencap","-p"))
        (args.out/(name+".activity.txt")).write_bytes(adb("shell","dumpsys","activity","activities"))
    try:
        results["api"] = adb("shell","getprop","ro.build.version.sdk").decode().strip()
        results["device"] = adb("shell","getprop","ro.product.model").decode().strip()
        results["abi"] = adb("shell","getprop","ro.product.cpu.abilist").decode().strip()
        results["standalone_packages_before"] = [p for p in adb("shell","pm","list","packages").decode().splitlines() if p in ("package:testmungo.store","package:kr.co.millie.millieshelf","package:kr.co.influential.youngkangapp")]
        results["install"] = adb("install","-r","--no-incremental",str(args.apk),timeout=args.install_timeout).decode(errors="replace")
        if not any(line.strip()=="Success" for line in results["install"].splitlines()):
            raise RuntimeError(results["install"])
        paths=adb("shell","pm","path",PACKAGE).decode().splitlines()
        if len(paths)!=1 or not paths[0].startswith("package:"):
            raise RuntimeError("Unexpected installed package paths: "+repr(paths))
        results["installed_sha256"]=adb("shell","sha256sum",paths[0][8:]).decode().split()[0]
        if results["installed_sha256"]!=results["sha256"]:
            raise RuntimeError("Installed candidate differs from input APK")
        before_exits=capture_exit_info()
        (args.out/"exit-info-before.txt").write_text(before_exits,encoding="utf-8")
        resolved=adb("shell","cmd","package","resolve-activity","--brief","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER","-p",PACKAGE).decode(errors="replace")
        components=[line.strip() for line in resolved.splitlines() if line.strip().startswith(PACKAGE+"/")]
        if len(components)!=1:
            raise RuntimeError("Launcher component resolution failed: "+resolved)
        launch=adb("shell","am","start","-W","-n",components[0],timeout=120).decode(errors="replace")
        results["launch"]=launch
        print("EXPLICIT_LAUNCH",launch,flush=True)
        if "Error:" in launch or "Status: ok" not in launch:
            raise RuntimeError("Launcher start failed: "+launch)
        wait_route("")
        snapshot("initial")
        results["initial_main"]=foreground()
        tap("화면 전환")
        labels,_=ui_state()
        print("MENU_OPTIONS",sorted(labels.intersection(ROUTES)),flush=True)
        if not set(ROUTES).issubset(labels) or any("밀리의 서재" in s for s in labels):
            raise RuntimeError("Unexpected menu labels")
        results["startup"]=startup_status()
        if not results["startup"]["menu_ready"] or results["startup"]["menu_before_ready"]:
            raise RuntimeError("Invalid host menu readiness sequence")
        for i,label in enumerate(("윌라",)):
            row={"label":label,"pass":False,"samples":[]}
            results["routes"].append(row)
            try:
                baseline=capture_exit_info()
                before=adb("shell","pidof",PACKAGE,check=False).decode().strip()
                row["pid_before"]=before
                guest_process=PACKAGE+":willa"
                row["guest_process"]=guest_process
                guest_before=adb("shell","pidof",guest_process,check=False).decode().strip()
                row["guest_pid_before_click"]=guest_before
                if not guest_before or not before:
                    raise RuntimeError("Guest or host process not ready before click")
                tap(label)
                click_time=time.monotonic()
                reached=False
                dead=False
                guest_seen=False
                for sample in range(24):
                    phase=foreground()
                    pid=adb("shell","pidof",PACKAGE,check=False).decode().strip()
                    guest_pid=adb("shell","pidof",guest_process,check=False).decode().strip()
                    point={"seconds":round(time.monotonic()-click_time,2),"package":phase[0],"activity":phase[1],"host_pid":pid,"guest_pid":guest_pid}
                    row["samples"].append(point)
                    print("GUEST_SAMPLE",label,json.dumps(point,ensure_ascii=False),flush=True)
                    if not retains_pid(before,pid) or (guest_before and not retains_pid(guest_before,guest_pid)):
                        dead=True
                        break
                    if guest_pid:
                        guest_seen=True
                    if phase==(PACKAGE,MAIN[label]):
                        reached=True
                    time.sleep(1)
                snapshot("guest-"+str(i))
                after=capture_exit_info()
                (args.out/("guest-"+str(i)+"-exit-info.txt")).write_text(after,encoding="utf-8")
                row["new_exit_records"]=sorted(exit_records(after)-exit_records(baseline))
                row["pid_changed"]=dead
                row["guest_pid_seen"]=guest_seen
                row["target_reached"]=reached
                row["pass"]=bool(reached and not dead and not row["new_exit_records"] and foreground()==(PACKAGE,MAIN[label]))
                row["final_activity"]=foreground()
                try:
                    labels,raw=ui_state()
                    print("FINAL_UI",sorted(s[:45] for s in labels)[:25],flush=True)
                    row["switch_visible"]="화면 전환" in labels
                except Exception as e:
                    print("UI_STATE_UNAVAILABLE",str(e)[:200],flush=True)
                # This focused test distinguishes a live guest entry from reaching the main screen.
                row["entry_survived"]=bool(guest_seen and not dead and not row["new_exit_records"] and foreground()[0]==PACKAGE and foreground()[1].startswith(ROUTES[label]))
                guestlog=adb("logcat","-d","-s","ReaderGuest:I","DUAL_INIT_TRIAL:I","AndroidRuntime:E",check=False).decode(errors="replace")
                (args.out/("guest-"+str(i)+"-log.txt")).write_text(guestlog,encoding="utf-8")
                print("GUEST_RUNTIME",label,"\n".join(line for line in guestlog.splitlines()
                    if any(k in line for k in ("ReaderGuest","FLOAT_","FATAL EXCEPTION","Caused by:","Process: com.kyobo.ebook")))[-10000:],flush=True)
            except Exception as exc:
                row["error"]=str(exc)
                row["pass"]=False
                snapshot("guest-error-"+str(i))
        results["pass"]=(len(results["routes"])==1 and all(x["pass"] for x in results["routes"])
                         and not results["standalone_packages_before"])
    except Exception as exc:
        results["error"]=str(exc)
    finally:
        try:
            (args.out/"logcat.txt").write_bytes(adb("logcat","-d","-v","threadtime",check=False))
        except Exception:
            pass
        try:
            results["startup"]=startup_status()
            if "before_exits" in locals():
                after=capture_exit_info()
                results["startup_exit_records"]=sorted(exit_records(after)-exit_records(before_exits))
            tagged=adb("logcat","-d","-s","ReaderGuest:I","ReaderStartup:I",check=False).decode(errors="replace")
            print("FOREGROUND_ROUTE_TRACE",flush=True)
            combined=adb("logcat","-d","-v","threadtime",check=False).decode(errors="replace")
            for line in combined.splitlines():
                if any(x in line for x in ("GUEST_INIT_BEGIN","FLOAT_MENU_CLICK","FLOAT_START_ACTIVITY","willa resumed","FATAL EXCEPTION")) or (":willa" in line and "Start proc" in line):
                    print("ROUTE_TRACE",line[:420],flush=True)
            print("STARTUP_RUNTIME_LOG",tagged[-18000:],flush=True)
            print("READER_STARTUP_EVIDENCE",json.dumps(results["startup"],ensure_ascii=False),flush=True)
        except Exception:
            pass
        (args.out/"result.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
        try:
            crash=adb("logcat","-d","-b","crash",check=False).decode(errors="replace")
            print("CRASH_SUMMARY", "\n".join(line for line in crash.splitlines()
                if re.search(r"FATAL EXCEPTION|Process: com\.kyobo\.ebook|Caused by:|Resources\$NotFoundException|ClassNotFoundException|UnsatisfiedLinkError",line))[-6000:],flush=True)
            tagged=adb("logcat","-d","-s","DUAL_INIT_TRIAL:I",check=False).decode(errors="replace")
            print("MENU_LOG", "\n".join(line for line in tagged.splitlines() if "FLOAT_" in line)[-5000:],flush=True)
        except Exception:
            pass
        print(json.dumps(results,ensure_ascii=False,indent=2))
    return 0 if results["pass"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
