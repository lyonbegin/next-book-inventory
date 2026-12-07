"""Check that the normal launcher actually drives ordered module initialization."""
import os,pathlib,re,subprocess,time
P='kr.hitel.kyobopair.qa';E=pathlib.Path('evidence/hub');E.mkdir(parents=True,exist_ok=True)
def adb(*args,check=True,timeout=40):
    q=subprocess.run(['adb',*args],capture_output=True,text=True,timeout=timeout)
    if check and q.returncode:raise RuntimeError(q.stderr or q.stdout)
    return q.stdout
def readlog():
    return adb('logcat','-d','-v','threadtime','-s','KY_PAIR_HUB:I','KY_PAIR_QA:I','AndroidRuntime:E')
def crash():
    c=adb('logcat','-b','crash','-d','-v','threadtime',check=False)
    e=adb('logcat','-b','events','-d','-v','threadtime',check=False)
    events='\n'.join(l for l in e.splitlines() if P in l and re.search(r'am_crash|am_anr|am_proc_died',l))
    if P in c or re.search(r'am_crash|am_anr',events):
        print('HUB_TARGET_CRASH',c[-18000:],events,flush=True);return True
    return False
adb('shell','svc','wifi','disable');adb('shell','svc','data','disable')
print('ABI',adb('shell','getprop','ro.product.cpu.abilist').strip(),flush=True)
out=adb('install',os.environ['RUNNER_TEMP']+'/kyobo-pair/candidate.apk',timeout=180)
print(out,flush=True);assert 'Success' in out
query=adb('shell','cmd','package','query-activities','--brief','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER',P)
print('LAUNCHER_QUERY',query,flush=True)
launchers=set(re.findall(re.escape(P)+r'/[A-Za-z0-9_.$]+',query))
assert len(launchers)==1 and next(iter(launchers)).endswith('HubActivity'),launchers
adb('logcat','-b','all','-c')
start=adb('shell','am','start','-W','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER','-p',P)
print('HUB_NORMAL_START',start,flush=True);assert 'Status: ok' in start
markers=['HUB_APPLICATION_READY','HUB_START_STORE','STORE_APPLICATION_RETURNED','HUB_STORE_READY','HUB_START_EBOOK','EBOOK_APPLICATION_RETURNED','HUB_ALL_READY','HUB_OPEN mok.android.ui.activity.intro.IntroActivity']
ready=False
for i in range(25):
    time.sleep(4);log=readlog()
    if crash() or 'HUB_BLOCKED' in log:
        print(log[-20000:],flush=True);raise SystemExit(1)
    positions=[log.find(k) for k in markers]
    if all(x>=0 for x in positions):
        assert positions==sorted(positions),positions;ready=True;break
    if i%3==0:print('HUB_WAIT',i*4,positions,flush=True)
print('HUB_LOG',log[-24000:],flush=True);assert ready,'ordered readiness not reached'
for i in range(12):
    time.sleep(10)
    fg=adb('shell','dumpsys','activity','activities')
    fg='\n'.join(l.strip() for l in fg.splitlines() if re.search(r'topResumedActivity|mResumedActivity',l))
    pid=adb('shell','pidof',P,check=False).strip()
    print('HUB_SURVIVAL',i+1,pid,fg,flush=True)
    if crash() or P+'/' not in fg or not pid:raise SystemExit(1)
    if i in (0,5,11):
        try:
            adb('shell','uiautomator','dump','/sdcard/hub-qa.xml',timeout=20)
            (E/f'ui-{i}.xml').write_text(adb('shell','cat','/sdcard/hub-qa.xml'))
        except Exception as e:print('HUB_UI_DUMP_ERROR',type(e).__name__,flush=True)
print('HUB_ORDERED_STARTUP_PASS: single launcher, two readiness callbacks, 120s foreground survival; not full functional QA',flush=True)
