#!/usr/bin/env python3
"""Private offline black-box QA: launcher, delayed crashes, home and search UI."""
import pathlib, os, subprocess, time, re, xml.etree.ElementTree as ET
P='kr.hitel.kyobopair.qa'
E=pathlib.Path('evidence/extended');E.mkdir(parents=True,exist_ok=True)
def adb(*args,timeout=25,check=True):
    x=subprocess.run(['adb',*args],capture_output=True,text=True,timeout=timeout)
    if check and x.returncode:raise RuntimeError(x.stderr or x.stdout)
    return x.stdout
def save(name,txt):
    (E/name).write_text(txt,encoding='utf-8')
def foreground():
    s=adb('shell','dumpsys','activity','activities')
    return '\n'.join(l.strip() for l in s.splitlines() if re.search(r'topResumedActivity|mResumedActivity',l))
def logs(name):
    # Retain only target-process errors in console; private diagnostic text on runner.
    c=adb('logcat','-b','crash','-d','-v','threadtime',check=False)
    ev=adb('logcat','-b','events','-d','-v','threadtime',check=False)
    a=adb('logcat','-b','main','-b','system','-d','-v','threadtime',check=False)
    save(name+'.crash.txt',c);save(name+'.events.txt',ev)
    target_events=[l for l in ev.splitlines() if P in l and re.search(r'am_crash|am_anr|am_proc_died|am_kill|am_proc_start',l)]
    save(name+'.target.txt','\n'.join(l for l in a.splitlines() if P in l or re.search(r'FATAL EXCEPTION|AndroidRuntime.*(Caused by:|Exception|Error)',l)))
    crash=P in c or any(re.search(r'am_crash|am_anr',l) for l in target_events)
    print('TARGET_EVENTS',name,'\n'.join(target_events[-30:]),flush=True)
    if crash:print('TARGET_CRASH',name,c[-18000:],flush=True)
    return crash
def dump(name):
    try:
        adb('shell','uiautomator','dump','/sdcard/kyobo-qa-window.xml',timeout=15)
        x=adb('shell','cat','/sdcard/kyobo-qa-window.xml');save(name+'.xml',x)
        return ET.fromstring(x)
    except (RuntimeError,subprocess.TimeoutExpired,ET.ParseError) as e:
        print('UI_DUMP_UNAVAILABLE',name,str(e),flush=True);return None
def search_node(tree):
    if tree is None:return None
    for n in tree.iter('node'):
        a=n.attrib
        if a.get('package')!=P or a.get('enabled')!='true':continue
        if not re.search(r'검색|search', ' '.join(a.get(k,'') for k in ('text','content-desc','resource-id')),re.I):continue
        if a.get('clickable')=='true' or a.get('class','').endswith('EditText'):
            return a
    return None
def tap(a):
    b=list(map(int,re.findall(r'\d+',a.get('bounds',''))))
    if len(b)!=4 or b[2]<=b[0] or b[3]<=b[1]:raise RuntimeError('invalid bounds')
    adb('shell','input','tap',str((b[0]+b[2])//2),str((b[1]+b[3])//2))
def edits(t):
    if t is None:return []
    return [n.attrib for n in t.iter('node') if n.attrib.get('package')==P and n.attrib.get('class','').endswith('EditText') and n.attrib.get('enabled')=='true' and re.search('search|검색', ' '.join(n.attrib.get(k,'') for k in ('text','content-desc','resource-id')),re.I)]
print('ABI',adb('shell','getprop','ro.product.cpu.abilist').strip(),flush=True)
adb('shell','svc','wifi','disable');adb('shell','svc','data','disable')
print(adb('install',os.environ['RUNNER_TEMP']+'/kyobo-pair/candidate.apk',timeout=180),flush=True)
launcher=adb('shell','cmd','package','resolve-activity','--brief','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER',P).strip().splitlines()[-1]
print('RESOLVED_LAUNCHER',launcher,flush=True)
query=adb('shell','cmd','package','query-activities','--brief','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER',P)
save('launcher-query.txt',query)
launchers=list(dict.fromkeys(re.findall(re.escape(P)+r'/[A-Za-z0-9_.$]+',query)))
print('DECLARED_LAUNCHERS',launchers,flush=True)
failures=[]
if not launcher.startswith(P+'/'):
    failures.append('implicit launcher resolution ambiguous or unavailable: '+launcher)
# Multiple launcher activities are not by themselves proof of a crash.
# Continue each actual launcher test even if implicit resolution fails.
targets=[('launcher-'+str(i+1),x) for i,x in enumerate(launchers)]
for label,x in [('store',P+'/mok.android.ui.activity.intro.IntroActivity'),('ebook',P+'/com.kyobo.ebook.common.b2c.ui.introV2.IntroV2DefaultAlias')]:
    if not any(c==x for _,c in targets):targets.append((label,x))
if not launchers:failures.append('no launcher activity enumerated')
print('TEST_TARGETS',targets,flush=True)
for name,component in targets:
    adb('shell','am','force-stop',P)
    adb('logcat','-b','all','-c')
    start=adb('shell','am','start','-W','-n',component,timeout=40,check=False)
    save(name+'.start.txt',start);print('START',name,start,flush=True)
    if 'Status: ok' not in start:failures.append(name+': launch failed')
    starttime=time.monotonic()
    search='NOT_REACHED'
    left=False
    for i in range(12):
        time.sleep(max(0,starttime+10*(i+1)-time.monotonic()))
        fg=foreground()
        pid=adb('shell','pidof',P,check=False).strip()
        ebookpid=adb('shell','pidof',P+':ebook',check=False).strip()
        print('CHECKPOINT',name,i+1,'PIDS',pid,ebookpid,'FOREGROUND',fg,flush=True)
        if P+'/' not in fg or not (pid or ebookpid):
            left=True
        if logs(name+f'-{i+1:02}'):
            failures.append(name+': target crash or ANR')
            break
        if i in (1,4,7,10) and search=='NOT_REACHED':
            t=dump(name+f'-{i+1:02}')
            a=search_node(t)
            if a and P+'/' in fg:
                tap(a);time.sleep(2)
                t=dump(name+'-search-open')
                fields=edits(t)
                if len(fields)==1:
                    tap(fields[0]);adb('shell','input','text','QA_TEST')
                    adb('shell','input','keyevent','66');time.sleep(3)
                    dump(name+'-search-result')
                    search='SUBMITTED_OFFLINE_RESULT_UNVERIFIED'
                else:search='SEARCH_OPENED_INPUT_UNVERIFIED'
                print('SEARCH_STATUS',name,search,flush=True)
    if left:failures.append(name+': foreground lost at checkpoint')
    if not search.startswith('SUBMITTED'):failures.append(name+': search input not verified')
    print('CASE_END',name,'SEARCH',search,'FOREGROUND_LOST',left,flush=True)
print('EXTENDED_QA_FAILURES',failures,flush=True)
print('LIMITATION: offline UI only; actual search results and ARM64 physical device unverified',flush=True)
raise SystemExit(1 if failures else 0)
