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
    "밀리의 서재": "kr.co.millie.",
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
    p.add_argument("--out", type=Path, default=Path("four-trial-evidence"))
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
                adb("shell","uiautomator","dump","/sdcard/four_trial_ui.xml",timeout=15)
                root = ET.fromstring(adb("shell","cat","/sdcard/four_trial_ui.xml"))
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
        adb("shell","uiautomator","dump","/sdcard/four_trial_ui.xml",timeout=25)
        raw=adb("shell","cat","/sdcard/four_trial_ui.xml").decode(errors="replace")
        root=ET.fromstring(raw)
        labels={v for node in root.iter("node") for v in (node.get("text"),node.get("content-desc")) if v}
        return labels,raw
    MAIN = {
        "교보문고": "testmungo.mok.android.ui.activity.main.MainActivity",
        "교보eBook": "com.kyobo.ebook.common.b2c.ui.mainV3.activity.MainV3Activity",
        "밀리의 서재": "kr.co.millie.millieshelf.kotlin.ui.MainTabActivity",
        "윌라": "kr.co.influential.youngkangapp.scene.activity.MainActivity",
    }
    def startup_status():
        raw=adb("logcat","-d","-s","FourStartup:I","DUAL_INIT_TRIAL:I",check=False,timeout=15).decode(errors="replace")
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
    def settle_main(label=None):
        # Match previous successful host test's ordinary first-run UI confirmations.
        # Never click login, purchases, terms agreement, or security settings.
        allowed={"계속하기","계속","확인","다음","시작하기","건너뛰기","시작",
                 "Continue","OK","Next","Skip","Get started","닫기","나중에","Not now"}
        deadline=time.monotonic()+150
        last=("", "")
        overlay_confirmed=False
        while time.monotonic()<deadline:
            last=foreground()
            if label is None:
                status=startup_status()
                if status["menu_before_ready"]:
                    results["startup"]=status
                    raise RuntimeError("Menu exposed before the host menu was ready")
                if status["verdict"] and not status["menu_ready"]:
                    results["startup"]=status
                    raise RuntimeError("Startup barrier blocked menu: "+status["verdict"])
            try:
                _,raw=ui_state()
                root=ET.fromstring(raw)
                nodes=list(root.iter("node"))
                visible=[(n.get("text"),n.get("content-desc"),n.get("resource-id")) for n in nodes
                         if n.get("clickable")=="true" and (n.get("text") or n.get("content-desc") or n.get("resource-id"))]
                print("FIRST_RUN",last,[(t if t in allowed or r in ("android:id/button1","android:id/button2") else "",c if c in allowed else "",r) for t,c,r in visible][:30],flush=True)
                (args.out/"last-onboarding.xml").write_text(raw,encoding="utf-8")
                # Follow the baseline's normal Android UI on this isolated emulator.
                # Only touch the test package's own permission prompt/settings entry.
                perm=next((n for n in nodes if n.get("resource-id","").endswith((":id/permission_allow_button",":id/permission_allow_foreground_only_button"))),None)
                if perm is not None:
                    x,y=bounds_center(perm.get("bounds",""))
                    adb("shell","input","tap",str(x),str(y))
                    time.sleep(3)
                    continue
                if last[0]=="com.android.settings":
                    print("SETTINGS_UI_LABELS",[(n.get("text") or n.get("content-desc"),n.get("checked")) for n in nodes if (n.get("text") or n.get("content-desc")) in ("교보eBook","Allow display over other apps","Display over other apps","Allowed","Not allowed","Navigate up")],flush=True)
                    app_entry=next((n for n in nodes if n.get("text")=="교보eBook"),None)
                    switches=[n for n in nodes if n.get("checkable")=="true" or n.get("class","").endswith("Switch")]
                    if app_entry is not None and switches:
                        switch=switches[0]
                        if switch.get("checked")=="true":
                            overlay_confirmed=True
                            adb("shell","input","keyevent","4")
                        else:
                            x,y=bounds_center(switch.get("bounds",""))
                            adb("shell","input","tap",str(x),str(y))
                            print("TEST_APP_OVERLAY_PERMISSION_UI_TAP",flush=True)
                    elif overlay_confirmed:
                        adb("shell","input","keyevent","4")
                    elif app_entry is not None:
                        x,y=bounds_center(app_entry.get("bounds",""))
                        adb("shell","input","tap",str(x),str(y))
                    time.sleep(3)
                    continue
                if last[0]==PACKAGE and find_clickable(nodes,"화면 전환"):
                    print("FLOAT_MENU_ACTUALLY_VISIBLE",last,flush=True)
                    return last
                activity=last[1].lower()
                ordinary=last[0]==PACKAGE and any(k in activity for k in ("permission","intro","splash","onboarding","guide","welcome"))
                if ordinary:
                    # Evaluate every matching node rather than stopping at a hidden duplicate.
                    for label_text in sorted(allowed):
                        hit=find_clickable(nodes,label_text)
                        if hit:
                            x,y=hit
                            adb("shell","input","tap",str(x),str(y))
                            print("FIRST_RUN_UI_CLICK",label_text,x,y,flush=True)
                            time.sleep(3)
                            break
                elif last[0] in ("com.google.android.permissioncontroller","com.android.permissioncontroller"):
                    for n in nodes:
                        if n.get("resource-id","").endswith((":id/permission_allow_button",":id/permission_allow_foreground_only_button")):
                            x,y=bounds_center(n.get("bounds",""))
                            adb("shell","input","tap",str(x),str(y))
                            time.sleep(2)
                            break
            except (RuntimeError,ValueError,ET.ParseError,subprocess.TimeoutExpired) as exc:
                print("FIRST_RUN_UI_UNAVAILABLE",type(exc).__name__,str(exc)[:300],flush=True)
            time.sleep(2)
        raise RuntimeError("main/menu not reached: "+repr(last))
    def exercise_subpage(label,prefix,index):
        labels,raw=ui_state()
        main_activity=foreground()
        (args.out/("route-"+str(index)+"-before.xml")).write_text(raw,encoding="utf-8")
        candidates=("검색","서재","내 서재","나의 서재","오디오북","카테고리","분야","추천","마이","MY","홈","둘러보기")
        for candidate in candidates:
            if candidate not in labels: continue
            tap(candidate)
            time.sleep(5)
            after,raw_after=ui_state()
            (args.out/("route-"+str(index)+"-subpage.xml")).write_text(raw_after,encoding="utf-8")
            if after==labels and foreground()[1].startswith(prefix):
                continue
            pkg,activity=wait_route(prefix)
            snapshot("route-"+str(index)+"-subpage")
            adb("shell","input","keyevent","4")
            returned_activity=wait_route(prefix)
            returned_labels,returned_raw=ui_state()
            (args.out/("route-"+str(index)+"-returned.xml")).write_text(returned_raw,encoding="utf-8")
            snapshot("route-"+str(index)+"-returned")
            # Reopening the module via the floating menu is not a successful Back.
            returned=(returned_activity==main_activity and returned_labels==labels)
            return {"label":candidate,"changed":True,"activity":activity,"returned":returned}
        return {"changed":False,"reason":"no visibly changed non-transactional navigation page"}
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
        results["initial_main"]=settle_main()
        results["startup"]=startup_status()
        if not results["startup"]["menu_ready"] or results["startup"]["menu_before_ready"]:
            raise RuntimeError("Invalid host menu readiness sequence")
        # Focus exclusively on the reported instant exit after the guest-menu click.
        # A host-main launch is setup, not a host functional test.
        for i,label in enumerate(("밀리의 서재",)):
            row={"label":label,"pass":False,"samples":[]}
            results["routes"].append(row)
            try:
                if i and foreground()!=(PACKAGE,MAIN["교보문고"]):
                    # Reuse the already-initialized applications, not a second cold startup.
                    if foreground()[0]!=PACKAGE:
                        adb("shell","am","start","-W","-n",components[0])
                    else:
                        tap("화면 전환")
                        tap("교보문고")
                    settle_main("교보문고")
                baseline=capture_exit_info()
                before=adb("shell","pidof",PACKAGE,check=False).decode().strip()
                row["pid_before"]=before
                guest_process=PACKAGE+(":millie" if label=="밀리의 서재" else ":willa")
                row["guest_process"]=guest_process
                guest_before=adb("shell","pidof",guest_process,check=False).decode().strip()
                row["guest_pid_before_click"]=guest_before
                cold=label=="밀리의 서재"
                if cold and guest_before:
                    raise RuntimeError("Millie already running before first foreground click")
                if not cold and not guest_before:
                    raise RuntimeError("Guest process not ready before click")
                tap("화면 전환")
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
                    if cold and not guest_before and guest_pid:
                        guest_before=guest_pid
                    if not retains_pid(before,pid) or (guest_before and not retains_pid(guest_before,guest_pid)):
                        dead=True
                        break
                    if cold and not guest_before and sample>=4:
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
            tagged=adb("logcat","-d","-s","ReaderGuest:I","FourStartup:I",check=False).decode(errors="replace")
            print("FOREGROUND_ROUTE_TRACE",flush=True)
            combined=adb("logcat","-d","-v","threadtime",check=False).decode(errors="replace")
            for line in combined.splitlines():
                if any(x in line for x in ("MILLIE_FOREGROUND_INTRO","MILLIE_ANDROID_HANDOFF","MILLIE_FRAMEWORK_CONTEXT","GUEST_INIT_BEGIN","FLOAT_MENU_CLICK","FLOAT_START_ACTIVITY","millie resumed","MILLIE_FACTORY","FATAL EXCEPTION")) or (":millie" in line and "Start proc" in line):
                    print("ROUTE_TRACE",line[:420],flush=True)
            print("STARTUP_RUNTIME_LOG",tagged[-18000:],flush=True)
            print("FOUR_STARTUP_EVIDENCE",json.dumps(results["startup"],ensure_ascii=False),flush=True)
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
    result=main()
    # Compare only on this workflow's disposable Redroid, after integrated evidence is saved.
    import os,sys
    if (os.getenv("GITHUB_ACTIONS")=="true" and Path("input/millie.xapk").exists()
            and "127.0.0.1:5555" in sys.argv and Path("work/build/parts").is_dir()):
        pkg="kr.co.millie.millieshelf"
        def control(*args):
            proc=subprocess.run(["adb","-s","127.0.0.1:5555",*map(str,args)],capture_output=True,
                                  timeout=70,text=True,errors="replace")
            return (proc.stdout+proc.stderr).strip()
        try:
            parts=sorted(Path("work/build/parts").glob("*.apk"))
            if len(parts)!=4 or control("shell","pm","path",pkg):raise ValueError("Unexpected baseline")
            install=control("install-multiple",*parts)
            print("ORIGINAL_INSTALL",install,flush=True)
            if "Success" in install:
                try:
                    print("ORIGINAL_PATH",control("shell","pm","path",pkg))
                    time.sleep(3)
                    component=control("shell","cmd","package","resolve-activity","--brief","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",pkg).splitlines()
                    print("ORIGINAL_RESOLVE",component)
                    target=next((x for x in component if x.startswith(pkg+"/")),pkg+"/.kotlin.ui.intro.IntroActivity")
                    # Repeat the exact two UI clicks, now that PackageManager owns the four stock APKs.
                    host = control("shell","cmd","package","resolve-activity","--brief","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER","-p",PACKAGE)
                    launcher=next(x.strip() for x in host.splitlines() if x.strip().startswith(PACKAGE+"/"))
                    # Restore the disposable host to its own launcher instead of bringing the stale guest task forward.
                    control("shell","am","force-stop",PACKAGE)
                    print("CONTROL_HOST",control("shell","am","start","-W","-f","0x10008000","-n",launcher))
                    def click_stock(label):
                        for _ in range(12):
                            control("shell","uiautomator","dump","/sdcard/stock_ui.xml")
                            try:
                                ui=ET.fromstring(control("shell","cat","/sdcard/stock_ui.xml"))
                            except ET.ParseError:
                                continue
                            for node in ui.iter("node"):
                                if label not in (node.get("text"),node.get("content-desc")):continue
                                try:x,y=bounds_center(node.get("bounds",""))
                                except ValueError:continue
                                control("shell","input","tap",x,y)
                                print("STOCK_UI_CLICK",label,x,y,flush=True)
                                return True
                            time.sleep(1)
                        return False
                    time.sleep(4)
                    tapped=click_stock("화면 전환") and click_stock("밀리의 서재")
                    time.sleep(4)
                    start="floating stock request" if tapped and control("shell","pidof",pkg) else "Error: stock not active"
                    print("STOCK_MENU_RESULT",start,flush=True)
                    if "Error" in start or "Exception" in start:
                        print("ORIGINAL_FIRST_ATTEMPT",start)
                        print("ORIGINAL_COMPONENTS",[x.strip() for x in control("shell","dumpsys","package",pkg).splitlines() if "Activity" in x or "enabled=" in x][:12])
                        start=control("shell","am","start","-W","-n",target)
                    print("ORIGINAL_START",start,flush=True)
                    for wait in (2,10):
                        time.sleep(wait)
                        pid=control("shell","pidof",pkg)
                        print("ORIGINAL_PID",pid,"FOCUS",[x.strip() for x in control("shell","dumpsys","activity","activities").splitlines() if "mResumedActivity" in x][:1],flush=True)
                    for line in control("logcat","-d","-v","threadtime").splitlines():
                        if ("AG_Loader" in line or "exited cleanly" in line) or (pkg in line and any(k in line for k in ("am_proc_died","am_crash","Displayed","Start proc","has died"))):
                            print("CONTROL_LOG",line[:260])
                finally:print("CONTROL_CLEANUP",control("uninstall",pkg))
        except Exception as exc:print("CONTROL_ERROR",type(exc).__name__)
    raise SystemExit(result)
