#!/usr/bin/env python3
"""Read-only runtime baseline on an isolated, offline QA emulator.
No attach to protected processes, raw memory dumps, or changes to debugging flags.
System trace and memory accounting are not exhaustive method or class inventories.
"""
import pathlib, subprocess, re, sys, time
from perfetto.trace_processor import TraceProcessor
apk=pathlib.Path(sys.argv[1]);pkg=sys.argv[2];label=sys.argv[3]
assert label in ('hub','store','ebook')
assert pkg in ('kr.hitel.kyobopair.qa','mok.android','com.kyobo.ebook.common.b2c')
out=pathlib.Path('evidence/runtime')/label;out.mkdir(parents=True,exist_ok=True)
def run(*args, timeout=30, check=True):
    q=subprocess.run(args,text=True,capture_output=True,timeout=timeout)
    if check and q.returncode:raise RuntimeError(q.stderr or q.stdout)
    return q.stdout+q.stderr
def adb(*a,**kw):return run('adb',*a,**kw)
def save(n,s): (out/n).write_text(s,encoding='utf-8')
print('TARGET',label,pkg,flush=True)
adb('shell','svc','wifi','disable');adb('shell','svc','data','disable')
files=[str(apk)] if apk.is_file() else [str(p) for p in sorted(apk.glob('*.apk'))]
assert files,'missing approved inputs'
cmd=['install','--no-incremental'] if len(files)==1 else ['install-multiple']
installed=adb(*cmd,*files,timeout=180);print('INSTALL',installed,flush=True);assert 'Success' in installed
package=adb('shell','dumpsys','package',pkg)
flags='\n'.join(x.strip() for x in package.splitlines() if re.search(r'flags=|privateFlags=|profileable|DEBUGGABLE',x,re.I))
save('profile-flags.txt',flags);print('PROFILE_FLAGS',flags,flush=True)
print('TOOLS',adb('shell','command -v perfetto; command -v simpleperf; command -v atrace',check=False),flush=True)
cats=adb('shell','atrace','--list_categories')
selected=[c for c in ('sched','freq','am','wm','dalvik','binder_driver','memory','view') if re.search(r'^\s*'+c+r'\s+-',cats,re.M)]
assert 'sched' in selected and 'am' in selected,selected
print('TRACE_CATEGORIES',selected,flush=True)
adb('shell','am','force-stop',pkg)
adb('logcat','-b','all','-c')
remote='/data/misc/perfetto-traces/kyobo-runtime-'+label+'.pftrace'
proc=subprocess.Popen(['adb','shell','perfetto','-o',remote,'-t','45s','-b','32mb',*selected],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
try:
    time.sleep(2)
    launcher=adb('shell','cmd','package','resolve-activity','--brief','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER',pkg).strip().splitlines()[-1]
    print('LAUNCHER',launcher,flush=True)
    if launcher.startswith(pkg+'/'):
        print('START',adb('shell','am','start','-W','-n',launcher,check=False),flush=True)
    else: print('BASELINE_LAUNCH_UNRESOLVED',flush=True)
    for i in range(4):
        time.sleep(6)
        info=adb('shell','dumpsys','meminfo',pkg,check=False)
        save('meminfo-'+str(i)+'.txt',info)
        metrics='\n'.join(x.strip() for x in info.splitlines() if re.search(r'Native Heap|Dalvik Heap|\\.dex mmap|\\.oat mmap|\\.art mmap|TOTAL PSS|TOTAL RSS|TOTAL SWAP',x,re.I))
        print('MEMORY_SAMPLE',i,metrics,flush=True)
        events=adb('logcat','-b','events','-d','-v','threadtime',check=False)
        save('events-'+str(i)+'.txt','\n'.join(x for x in events.splitlines() if pkg in x and re.search(r'am_proc_start|am_proc_died|am_crash|am_anr|am_create_activity|am_resume_activity',x)))
    trace_log,_=proc.communicate(timeout=65)
    print('PERFETTO_RECORD',proc.returncode,trace_log,flush=True)
    assert proc.returncode==0
finally:
    if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
trace=out/'system.pftrace'
adb('pull',remote,str(trace),timeout=90)
assert trace.stat().st_size>0
# Trace is analyzed locally on the private runner. Never upload full traces to an external viewer.
with TraceProcessor(trace=str(trace)) as tp:
    prefix=pkg.replace("'","''")
    queries={
      'processes':f"select pid,name from process where name='{prefix}' or name glob '{prefix}:*' order by pid",
      'threads':f"select p.name as process,t.name as thread,t.tid from thread t join process p using(upid) where p.name='{prefix}' or p.name glob '{prefix}:*' order by p.name,t.tid",
      'runtime_slices':f"select s.ts,s.dur,s.name,t.name as thread,p.name as process from slice s join thread_track tt on s.track_id=tt.id join thread t using(utid) join process p using(upid) where p.name='{prefix}' or p.name glob '{prefix}:*' order by s.ts limit 10000"
    }
    for key,sql in queries.items():
        rows=list(tp.query(sql))
        save(key+'.txt','\n'.join(str(row) for row in rows))
        print('TRACE_ROWS',key,len(rows),flush=True)
        if key=='processes':assert rows,'no target process observed'
        if key=='runtime_slices':
            counts={}
            for row in rows:
                n=str(row.name).lower()
                for k in ('binder','class','dex','jit','gc','activity','service'):
                    if k in n:counts[k]=counts.get(k,0)+1
            print('TRACE_EVENT_NAME_COUNTS',counts,flush=True)
crash=adb('logcat','-b','crash','-d','-v','threadtime',check=False)
if pkg in crash:print('TARGET_CRASH_OBSERVED',crash[-12000:],flush=True)
print('TRACE_CAPTURE_COMPLETE',label,'not a functional pass; individual class/method/heap visibility not established',flush=True)
