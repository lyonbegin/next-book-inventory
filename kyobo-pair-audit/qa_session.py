"""Private, offline QA session: fixed test procedure, declarative APK requests only."""
import base64, hashlib, json, os, pathlib, re, subprocess, time
root=pathlib.Path(os.environ['RUNNER_TEMP'])
apk=root/'kyobo-pair/candidate.apk'
repo=os.environ['GITHUB_REPOSITORY']
branch=os.environ['QA_BRANCH']
bt=pathlib.Path(os.environ['ANDROID_HOME'])/'build-tools/35.0.0'
deadline=int((root/'session-start').read_text())+330*60
package='kr.hitel.kyobopair.qa'
def cmd(args,timeout=90):
    return subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout,check=True).stdout
def report(s):
    print(s,flush=True)
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:f.write(s+'\n')
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def smoke():
    # Fixed checkout smoke script. No remote shell scripts or commands accepted.
    r=subprocess.run(['bash','kyobo-pair-ci/smoke.sh'],timeout=240)
    return r.returncode==0
failed=not smoke()
report('INITIAL_OFFLINE_SMOKE_'+('FAILED' if failed else 'PASSED'))
# The existing emulator is retained after an app test failure. Only exact,
# private release APKs with valid signatures and package name are accepted.
seen=set(); last=None; errors=0
while time.time()<deadline:
    if cmd(['adb','shell','getprop','sys.boot_completed'],15).strip()!='1':
        raise RuntimeError('emulator no longer ready')
    try:
        raw=cmd(['gh','api','--method','GET',f'repos/{repo}/contents/.github/kyobo-retest-request.json','-f',f'ref={branch}'],30)
        q=json.loads(base64.b64decode(json.loads(raw)['content']))
        errors=0
    except Exception as exc:
        errors+=1
        print('REQUEST_READ_ERROR',type(exc).__name__,errors,flush=True)
        if errors>=5:raise RuntimeError('request file unavailable repeatedly')
        time.sleep(30);continue
    action=q.get('action'); rev=q.get('revision')
    if not isinstance(rev,str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,100}',rev) or action not in ('idle','install','stop'):
        print('REQUEST_INVALID',flush=True);time.sleep(30);continue
    if action=='stop':
        report('SESSION_STOP_REQUESTED revision='+rev);break
    if action=='install' and rev not in seen:
        seen.add(rev)
        report('QA_REQUEST_STARTED revision='+rev)
        try:
            tag=q.get('release_tag','');name=q.get('asset_name','');want=q.get('sha256','')
            if not re.fullmatch(r'kyobo-[A-Za-z0-9._-]{1,110}',tag) or not re.fullmatch(r'[A-Za-z0-9._+-]{1,170}\.apk',name) or not re.fullmatch(r'[a-fA-F0-9]{64}',want):raise ValueError('invalid release reference')
            if json.loads(cmd(['gh','api',f'repos/{repo}'],30))['private'] is not True:raise ValueError('repository is not private')
            incoming=root/'kyobo-incoming.apk';incoming.unlink(missing_ok=True)
            cmd(['gh','release','download',tag,'--repo',repo,'--pattern',name,'--output',str(incoming)],240)
            if digest(incoming)!=want.lower():raise ValueError('SHA256 mismatch')
            cmd([str(bt/'apksigner'),'verify',str(incoming)])
            badging=cmd([str(bt/'aapt2'),'dump','badging',str(incoming)])
            if not re.search(r"^package: name='"+re.escape(package)+r"'",badging,re.M):raise ValueError('package mismatch')
            # Respect Android update signature and version checks; no fallback to removal or downgrade.
            result=cmd(['adb','install','-r',str(incoming)],240)
            if 'Success' not in result:raise RuntimeError('APK update failed')
            incoming.replace(apk)
            failed=not smoke()
            report('QA_REQUEST_'+('FAILED' if failed else 'PASSED')+' revision='+rev)
        except Exception as exc:
            failed=True
            report('QA_REQUEST_FAILED revision='+rev+' type='+type(exc).__name__)
            if isinstance(exc,subprocess.CalledProcessError) and exc.cmd[0]=='adb':print((exc.stdout or '')[-4000:],flush=True)
        report('SAME_EMULATOR_WAITING_FOR_NEXT_REVISION')
    elif rev!=last:
        print('QA_WAITING revision='+rev+' action='+action,flush=True)
    last=rev
    time.sleep(30)
report('QA_SESSION_ENDED last_test_failed='+str(failed))
if failed:raise SystemExit(1)
