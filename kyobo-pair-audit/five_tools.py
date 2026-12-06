import sys, pathlib, json, re, zipfile, subprocess, os, hashlib, collections, concurrent.futures, time
root=pathlib.Path(sys.argv[1]); ev=pathlib.Path(sys.argv[2]); ev.mkdir(exist_ok=True,parents=True)
apk=root/'candidate.apk'; tools=root/'audit-tools'; tools.mkdir(exist_ok=True); bt=pathlib.Path(os.environ['ANDROID_HOME'])/'build-tools/35.0.0'
def run(args, log, timeout=300, env=None):
    with (ev/log).open('w') as f:
        try: return subprocess.run(list(map(str,args)),stdout=f,stderr=subprocess.STDOUT,timeout=timeout,env=env).returncode
        except subprocess.TimeoutExpired:return 124
        except OSError as e:f.write(str(e));return 127
def need(args,log,timeout=300):
    rc=run(args,log,timeout)
    if rc:raise RuntimeError(f'{log}: exit {rc}')
def tail(name,n=10):
    p=ev/name
    return p.read_text(errors='replace').splitlines()[-n:] if p.exists() else []
def download(url,path):
    need(['curl','--fail','--location','--silent','--show-error','--retry','2','--output',path,url],path.name+'.download.log',120)
    return hashlib.sha256(path.read_bytes()).hexdigest()
def aapt():
    need([bt/'aapt2','dump','resources',apk],'aapt2-resources.txt')
    need([bt/'aapt2','dump','xmltree','--file','AndroidManifest.xml',apk],'aapt2-manifest.txt')
    lines=(ev/'aapt2-resources.txt').read_text().splitlines(); blocks=[]; current=None
    for line in lines:
        m=re.match(r'^\s*resource\s+(0x[0-9a-f]+)\s+(.*)',line,re.I)
        if m:
            current={'id':m[1],'name':m[2],'lines':[]};blocks.append(current)
        elif current:current['lines'].append(line)
    relevant=[]
    for x in blocks:
        if re.search(r'\bstyle/(AppTheme(?:_DEFAULT)?|Theme\.AppCompat\.Empty)$',x['name']) or x['id'].lower()=='0x80040316' or any('0x80040316' in l for l in x['lines']):
            relevant.append({'id':x['id'],'name':x['name'],'parent_config':[l.strip() for l in x['lines'] if re.search(r'parent=|^\s*\(|0x80040316|kyoboColor23',l,re.I)][:40]})
    return {'status':'completed','resource_count':len(blocks),'theme_evidence':relevant[:30]}
def andro():
    v=tools/'venv';need([sys.executable,'-m','venv',v],'andro-venv.log')
    need([v/'bin/pip','install','--disable-pip-version-check','androguard==4.1.3'],'andro-install.log',300)
    script=pathlib.Path(__file__).with_name('andro_probe.py')
    need([v/'bin/python',script,apk,ev/'androguard.json'],'androguard.log',420)
    return {'status':'completed',**json.loads((ev/'androguard.json').read_text())}
def apktool():
    jar=tools/'apktool.jar'; digest=download('https://github.com/iBotPeaches/Apktool/releases/download/v2.12.1/apktool_2.12.1.jar',jar)
    out=tools/'decoded'
    rc=run(['java','-Xmx1200m','-jar',jar,'d','-f','-s','--keep-broken-res','-p',tools/'framework','-o',out,apk],'apktool.log',420)
    xml=list(out.rglob('*.xml')); relevant=[]
    for p in xml:
        if 'values' not in str(p.parent):continue
        for line in p.read_text(errors='replace').splitlines():
            if re.search(r'kyoboColor23|<style name="(?:AppTheme_DEFAULT|AppTheme|Theme.AppCompat.Empty)"',line):
                relevant.append({'file':str(p.relative_to(out)),'line':line.strip()[:240]})
    return {'status':'completed' if rc==0 else 'partial_or_failed','exit':rc,'tool_sha256':digest,'decoded_xml':len(xml),'theme_evidence':relevant[:30],'log_tail':tail('apktool.log',6)}
def jadx():
    z=tools/'jadx.zip'; digest=download('https://github.com/skylot/jadx/releases/download/v1.5.3/jadx-1.5.3.zip',z)
    d=tools/'jadx';need(['unzip','-q',z,'-d',d],'jadx-unzip.log')
    env=dict(os.environ,JAVA_OPTS='-Xmx1800m')
    targets=['hitel.kyobopair.ebook.androidx.room.G','androidx.sqlite.db.framework.FrameworkSQLiteOpenHelper','hitel.kyobopair.ebook.androidx.work.impl.utils.ForceStopRunnable']
    records=[]
    for i,name in enumerate(targets):
        dest=tools/f'jadx-{i}'
        rc=run(['bash',d/'bin/jadx','-r','-j','1','--single-class',name,'-d',dest,apk],f'jadx-{i}.log',180,env)
        files=list(dest.rglob('*.java')); matches=[]
        for p in files:
            for no,line in enumerate(p.read_text(errors='replace').splitlines(),1):
                if re.search(r'(?i)onUpgrade|Migration|WorkDatabase|SQLiteOpenHelper|RoomDatabase|Dependency|index_|getWritableDatabase|androidx\.room|androidx\.sqlite',line):
                    matches.append({'line':no,'text':line.strip()[:220]})
        records.append({'class':name,'exit':rc,'java_files':len(files),'evidence':matches[:25],'log_tail':tail(f'jadx-{i}.log',4)})
    return {'status':'completed' if all(x['exit']==0 and x['java_files'] for x in records) else 'partial_or_failed','tool_sha256':digest,'targets':records}
def diffoscope():
    need(['sudo','apt-get','update','-qq'],'diffoscope-apt-update.log',180)
    need(['sudo','apt-get','install','-y','--no-install-recommends','diffoscope-minimal'],'diffoscope-install.log',300)
    prev=root/'link/combined-dex'; cur=tools/'final-dex';cur.mkdir(exist_ok=True)
    with zipfile.ZipFile(apk) as z:
        for name in z.namelist():
            if re.fullmatch(r'classes\d*\.dex',name) and name!='classes9.dex':(cur/name).write_bytes(z.read(name))
    if not prev.is_dir() or len(list(prev.glob('classes*.dex')))!=8:return {'status':'blocked','reason':'prior compiled DEX cache missing; no substitute baseline invented'}
    rc=run(['diffoscope','--exclude-directory-metadata','yes','--text',ev/'diffoscope.txt',prev,cur],'diffoscope.log',300)
    return {'status':'completed' if rc in (0,1) else 'failed','exit':rc,'comparison':'previous compiled 8 DEX vs 8 final packaged DEX; NOT original APKs','identical':rc==0,'log_tail':tail('diffoscope.log',5)}
funcs={'AAPT2':aapt,'Androguard':andro,'Apktool':apktool,'JADX':jadx,'Diffoscope':diffoscope}
results={}
def execute(name,fn):
    try:return name,fn()
    except Exception as e:return name,{'status':'failed','error':str(e)}
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
    for f in concurrent.futures.as_completed([pool.submit(execute,k,v) for k,v in funcs.items()]):
        k,v=f.result();results[k]=v
        print('TOOL_RESULT '+k+' '+json.dumps(v,ensure_ascii=True),flush=True)
report={'apk_sha256':hashlib.sha256(apk.read_bytes()).hexdigest(),'tools':results,'original_apk_comparison':'not performed: original bytes unavailable in this runner; only cached compiled DEX comparison','emulator_started':False}
(ev/'five-tool-report.json').write_text(json.dumps(report,indent=2))
print('FIVE_TOOL_STATUS '+json.dumps({k:v['status'] for k,v in results.items()}),flush=True)
