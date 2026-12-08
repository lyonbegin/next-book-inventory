"""Compare original and candidate on one disposable emulator; never patch APKs."""
import argparse, csv, re, subprocess, time
from pathlib import Path


def crash_kind(log, package, pids):
    own = re.compile(r'(?:Process:\s*|>>>\s*)' + re.escape(package) + r'(?=[:\s,]|$)')
    # A Java process marker or native tombstone marker is direct attribution.
    if own.search(log):
        return 'TARGET_CRASH'
    unknown = False
    for line in log.splitlines():
        if 'Fatal signal' not in line and 'FATAL EXCEPTION' not in line:
            continue
        # threadtime format: date time pid tid priority tag ...
        fields = line.split()
        pid = fields[2] if len(fields) > 4 and fields[2].isdigit() else None
        if pid in pids:
            return 'TARGET_CRASH'
        unknown = True
    return 'UNATTRIBUTED_CRASH' if unknown else ''


def classify(samples, launch_ok, crashes, package, pids, duration):
    crash = crash_kind(crashes, package, pids)
    if crash == 'TARGET_CRASH':
        return crash
    if not launch_ok:
        return 'LAUNCH_FAILED'
    if crash:
        return 'INCONCLUSIVE_CRASH_ATTRIBUTION'
    observed = [s for s in samples if s[0] >= 3.0]  # Explicit startup grace.
    if any(s[2] == 'PERMISSION' for s in observed):
        return 'BLOCKED_PERMISSION'
    if not observed or observed[-1][0] < duration - 2:
        return 'INCONCLUSIVE_OBSERVATION'
    if len(observed) < max(1, int((duration - 3) / 2)):
        return 'INCONCLUSIVE_OBSERVATION'
    if any(b[0] - a[0] > 2.5 for a, b in zip(observed, observed[1:])):
        return 'INCONCLUSIVE_OBSERVATION'
    if any(s[2] != 'TARGET' or not s[1] for s in observed):
        return 'NOT_STABLE'
    if len({s[1] for s in observed}) != 1:
        return 'PROCESS_RESTARTED'
    return 'OBSERVED_STABLE'  # Sampling result, not full functional acceptance.


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--adb', default='adb')
    ap.add_argument('--serial', required=True)
    ap.add_argument('--original-component', required=True)
    ap.add_argument('--candidate-component', required=True)
    ap.add_argument('--candidate-process', help='Default: candidate package; use package:ebook for internal module')
    ap.add_argument('--original-process')
    ap.add_argument('--seconds', type=int, default=30)
    ap.add_argument('--disposable-emulator', action='store_true', help='Explicitly allow clearing the two test packages')
    ap.add_argument('--output', default='startup-evidence')
    args = ap.parse_args()
    if args.seconds < 10:
        ap.error('--seconds must be >= 10')
    if not args.disposable_emulator:
        ap.error('This test clears app data; requires --disposable-emulator on an emulator')
    adb = [args.adb, '-s', args.serial]
    def run(*parts, timeout=10):
        result = subprocess.run(adb + list(parts), capture_output=True, text=True, timeout=timeout)
        if result.returncode:
            raise RuntimeError('ADB failed: ' + ' '.join(parts) + '\n' + result.stderr)
        return result.stdout
    if run('shell', 'getprop', 'ro.kernel.qemu').strip() != '1':
        raise RuntimeError('Refusing to clear data on a physical device')
    runs = []
    for label, component, process in [
        ('original', args.original_component, args.original_process),
        ('candidate', args.candidate_component, args.candidate_process),
    ]:
        if not re.fullmatch(r'[A-Za-z0-9_.]+/[A-Za-z0-9_.$]+', component):
            ap.error('Invalid component: ' + component)
        package = component.split('/')[0]
        process = process or package
        if not (process == package or process.startswith(package + ':')):
            ap.error('Process must belong to selected package')
        runs.append((label, component, package, process))
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=False)  # Never mix evidence from separate runs.
    env = '\n'.join(run('shell', 'getprop', prop).strip() for prop in [
        'ro.build.fingerprint', 'ro.build.version.sdk', 'ro.product.cpu.abilist', 'ro.dalvik.vm.native.bridge'])
    (output/'environment.txt').write_text(env)
    summary = []
    for label, component, package, process in runs:
        for _, _, target, _ in runs:
            run('shell', 'am', 'force-stop', target)
        if run('shell', 'pm', 'clear', package).strip() != 'Success':
            raise RuntimeError('pm clear failed for ' + package)
        run('shell', 'input', 'keyevent', 'KEYCODE_HOME')
        run('logcat', '-b', 'all', '-c')
        folder = output/label
        folder.mkdir()
        (folder/'package.txt').write_text(run('shell', 'dumpsys', 'package', package))
        samples, pids = [], set()
        with (folder/'all.log').open('w') as log, (folder/'launch.log').open('w') as launch:
            collector = subprocess.Popen(adb + ['logcat', '-b', 'all', '-v', 'threadtime'], stdout=log, stderr=subprocess.STDOUT)
            started = time.monotonic()
            launcher = subprocess.Popen(adb + ['shell', 'am', 'start', '-a', 'android.intent.action.MAIN', '-c', 'android.intent.category.LAUNCHER', '-n', component], stdout=launch, stderr=subprocess.STDOUT)
            try:
                for tick in range(args.seconds + 1):
                    delay = started + tick - time.monotonic()
                    if delay > 0:
                        time.sleep(delay)
                    elapsed = time.monotonic() - started
                    ps = run('shell', 'ps', '-A', '-o', 'PID,NAME')
                    current = set()
                    for line in ps.splitlines():
                        fields = line.split()
                        if len(fields) == 2:
                            pid, name = fields
                            if name == package or name.startswith(package + ':'):
                                pids.add(pid)
                            if name == process:
                                current.add(pid)
                    activities = run('shell', 'dumpsys', 'activity', 'activities')
                    top = '\n'.join(line for line in activities.splitlines() if re.search(r'(?:mResumedActivity|topResumedActivity)\s*[:=]', line))
                    (folder/f'activity-{tick:02d}.txt').write_text(activities)
                    state = 'PERMISSION' if 'GrantPermissionsActivity' in top else 'TARGET' if package + '/' in top else 'OTHER'
                    samples.append((elapsed, ','.join(sorted(current)), state))
                    if elapsed >= 10 and launcher.poll() is None:
                        launcher.kill()
                    if elapsed >= args.seconds:
                        break
            finally:
                if launcher.poll() is None:
                    launcher.kill()
                launcher.wait()
                collector.terminate()
                try:
                    collector.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    collector.kill(); collector.wait()
        crashes = run('logcat', '-d', '-b', 'crash', '-v', 'threadtime')
        (folder/'crash.log').write_text(crashes)
        launch_text = (folder/'launch.log').read_text()
        launch_ok = launcher.returncode == 0 and not re.search(r'Error:|Exception|Permission Denial', launch_text)
        outcome = classify(samples, launch_ok, crashes, package, pids, args.seconds)
        with (folder/'samples.csv').open('w', newline='') as f:
            writer=csv.writer(f);writer.writerow(['elapsed_seconds','process_pids','foreground']);writer.writerows(samples)
        summary.append((label, outcome))
        print(label, outcome, flush=True)
        run('shell', 'am', 'force-stop', package)
    with (output/'summary.csv').open('w', newline='') as f:
        writer=csv.writer(f);writer.writerow(['mode','result']);writer.writerows(summary)
    if summary[0][1] != 'OBSERVED_STABLE':
        print('BASELINE_NOT_VALID: candidate-specific cause cannot be inferred from this test')
    return 0 if all(result == 'OBSERVED_STABLE' for _,result in summary) else 1

if __name__ == '__main__':
    raise SystemExit(main())
