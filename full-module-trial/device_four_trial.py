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

def bounds_center(value):
    points = list(map(int, re.findall(r"-?\d+", value)))
    if len(points) != 4 or points[2] <= points[0] or points[3] <= points[1]:
        raise ValueError("invalid UI bounds")
    return ((points[0]+points[2])//2, (points[1]+points[3])//2)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--apk", type=Path, required=True)
    p.add_argument("--adb", default="adb")
    p.add_argument("--serial")
    p.add_argument("--out", type=Path, default=Path("four-trial-evidence"))
    p.add_argument("--timeout", type=int, default=45)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base = [args.adb] + (["-s", args.serial] if args.serial else [])
    results = {"apk": args.apk.name, "routes": [], "pass": False}
    with args.apk.open("rb") as f:
        results["sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
    def adb(*argv, check=True, timeout=120):
        proc = subprocess.run(base+list(argv), capture_output=True, timeout=timeout)
        if check and proc.returncode:
            raise RuntimeError(proc.stderr.decode(errors="replace") or proc.stdout.decode(errors="replace"))
        return proc.stdout
    def tap(label):
        deadline = time.monotonic()+args.timeout
        while time.monotonic()<deadline:
            try:
                adb("shell","uiautomator","dump","/sdcard/four_trial_ui.xml",timeout=15)
                root = ET.fromstring(adb("shell","cat","/sdcard/four_trial_ui.xml"))
                for node in root.iter("node"):
                    if label in (node.get("text"), node.get("content-desc")):
                        x,y = bounds_center(node.get("bounds",""))
                        adb("shell","input","tap",str(x),str(y))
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
    def snapshot(name):
        (args.out/(name+".png")).write_bytes(adb("exec-out","screencap","-p"))
        (args.out/(name+".activity.txt")).write_bytes(adb("shell","dumpsys","activity","activities"))
    try:
        results["device"] = adb("shell","getprop","ro.product.model").decode().strip()
        results["abi"] = adb("shell","getprop","ro.product.cpu.abilist").decode().strip()
        results["standalone_packages_before"] = [p for p in adb("shell","pm","list","packages").decode().splitlines() if p in ("package:testmungo.store","package:kr.co.millie.millieshelf","package:kr.co.influential.youngkangapp")]
        results["install"] = adb("install","-r",str(args.apk),timeout=300).decode(errors="replace")
        if "Success" not in results["install"]:
            raise RuntimeError(results["install"])
        adb("shell","monkey","-p",PACKAGE,"-c","android.intent.category.LAUNCHER","1")
        wait_route(ROUTES["교보eBook"])
        snapshot("initial")
        for i,(label,prefix) in enumerate(ROUTES.items()):
            row={"label":label,"pass":False}
            results["routes"].append(row)
            try:
                tap("화면 전환")
                tap(label)
                pkg,activity=wait_route(prefix)
                row.update({"pass":True,"package":pkg,"activity":activity})
                snapshot("route-"+str(i))
            except Exception as exc:
                row["error"]=str(exc)
                try:
                    adb("shell","am","force-stop",PACKAGE)
                    adb("shell","monkey","-p",PACKAGE,"-c","android.intent.category.LAUNCHER","1")
                    wait_route(ROUTES["교보eBook"])
                except Exception as recovery:
                    row["recovery_error"]=str(recovery)
                    break
        results["pass"]=len(results["routes"])==len(ROUTES) and all(x["pass"] for x in results["routes"]) and not results["standalone_packages_before"]
    except Exception as exc:
        results["error"]=str(exc)
    finally:
        try:
            (args.out/"logcat.txt").write_bytes(adb("logcat","-d","-v","threadtime",check=False))
        except Exception:
            pass
        (args.out/"result.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(results,ensure_ascii=False,indent=2))
    return 0 if results["pass"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
