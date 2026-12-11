"""Private input preflight, split normalization and independent tools.
No APK bytes are committed or published by this script."""
import argparse, hashlib, json, subprocess, zipfile, re, shutil
from pathlib import Path
EXPECTED={
 'Qanda':{
  'base.apk':'aa230dfd84e58a261c822dc603ae5903f51335dc488d18686304c23f36b2004c',
  'split_config.arm64_v8a.apk':'5f2e4af228710e5e36a9ddbf59f05f1938d059cc5c962e25446ceeafaafdc98c',
  'split_config.xxhdpi.apk':'79955d20025d11b8f895e4f2bc74c7b5a000b396caa2e0cabaf53a7b51096c47'},
 'Pulda':{
  'base.apk':'16ca4a0070491e3a90b6ebf755fccfe7586f18646624b0eb150033eba12c9b4d',
  'split_config.arm64_v8a.apk':'66d8fb9afbe645896a17cc710fbfb186c4897cb16cc37695509456290008f3ed',
  'split_config.ko.apk':'9f6868a74fda7a0707d336698df9dbc65e6a0fea5d9615d70fcd9baf787895f7',
  'split_config.xxhdpi.apk':'0fa62ad6a6db155a294c81e95a76a16a87f655e6fd9aaedd5e1375d6415965fd'}}
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def checked_zip(app,src,work):
 d=work/app/'splits';d.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(src) as z:
  entries=[x for x in z.infolist() if not x.is_dir()]
  assert len(entries)==len(EXPECTED[app])
  assert {Path(x.filename).name for x in entries}==set(EXPECTED[app])
  for x in entries:
   dest=d/Path(x.filename).name
   with z.open(x) as r,dest.open('wb') as w:shutil.copyfileobj(r,w)
   assert digest(dest)==EXPECTED[app][dest.name],f'Input mismatch: {app}/{dest.name}'
   with zipfile.ZipFile(dest) as a:assert a.testzip() is None
 return d
def run(args,log,ok=(0,)):
 log.parent.mkdir(parents=True,exist_ok=True)
 with log.open('wb') as f:
  result=subprocess.run([str(x) for x in args],stdout=f,stderr=subprocess.STDOUT)
 if result.returncode not in ok:raise RuntimeError(f'{args[0]} returned {result.returncode}: {log}')
def resource_ids(text):
 return {int(m.group(1),16):m.group(2) for m in re.finditer(r'^\s*resource\s+(0x[0-9a-fA-F]{8})\s+(\S+)',text,re.M)}
def payloads(apks):
 result={}
 for apk in apks:
  with zipfile.ZipFile(apk) as z:
   for n in z.namelist():
    if re.fullmatch(r'classes\d*\.dex',n) or n.startswith(('assets/','lib/')) and not n.endswith('/'):
     h=hashlib.sha256(z.read(n)).hexdigest()
     if n in result:assert result[n]==h,('Split path collision',n)
     result[n]=h
 return result
def normalize(app,d,work,args):
 target=work/app/'single.apk';ev=work/app/'evidence';ev.mkdir(exist_ok=True)
 inputs=sorted(d.glob('*.apk'));old={}
 for f in inputs:
  log=ev/(f.stem+'-resources.txt')
  with zipfile.ZipFile(f) as z:
   if 'resources.arsc' not in z.namelist():continue
  run([args.aapt2,'dump','resources',f],log)
  for k,v in resource_ids(log.read_text()).items():
   if k in old:assert old[k]==v,('Split ID name mismatch',k,old[k],v)
   old[k]=v
 run(['java','-jar',args.apkeditor,'m','-i',d,'-o',target],ev/'apkeditor.log')
 run([args.aapt2,'dump','resources',target],ev/'single-resources.txt')
 new=resource_ids((ev/'single-resources.txt').read_text())
 assert old==new,('Resource identity changed during split consolidation',len(old),len(new))
 before=payloads(inputs);after=payloads([target])
 assert all(after.get(k)==v for k,v in before.items()),'DEX/native/asset payload changed'
 run([args.aapt2,'dump','xmltree','--file','AndroidManifest.xml',target],ev/'manifest.txt')
 run(['java','-jar',args.apktool,'d','-f','-s','--keep-broken-res','-o',work/app/'decoded',target],ev/'apktool.log')
 run([args.jadx,'--no-res','-d',work/app/'jadx',target],ev/'jadx.log',ok=(0,1))
 run([args.diffoscope,'--max-report-size','2000000','--timeout','120','--text',ev/'diffoscope.txt',d/'base.apk',target],ev/'diffoscope.log',ok=(0,1))
 from androguard.core.apk import APK
 from androguard.core.dex import DEX
 a=APK(str(target));cls=set();meth=0
 for dex in a.get_all_dex():
  x=DEX(dex);cls.update(c.get_name() for c in x.get_classes());meth+=len(x.get_encoded_methods())
 info={'package':a.get_package(),'activities':a.get_activities(),'providers':a.get_providers(),
       'services':a.get_services(),'receivers':a.get_receivers(),'main_activities':sorted(a.get_main_activities()),
       'resources':len(new),'preserved_payloads':len(before),'class_count':len(cls),'defined_methods':meth}
 (ev/'classes.txt').write_text('\n'.join(sorted(cls))+'\n')
 (ev/'inventory.json').write_text(json.dumps(info,ensure_ascii=False,indent=2))
 return target,info,cls
def main():
 p=argparse.ArgumentParser()
 for k in ['qanda','pulda','work','apkeditor','apktool']:p.add_argument('--'+k,type=Path,required=True)
 for k in ['aapt2','jadx','diffoscope']:p.add_argument('--'+k,default=k)
 args=p.parse_args();args.work.mkdir(parents=True,exist_ok=True)
 q=checked_zip('Qanda',args.qanda,args.work);u=checked_zip('Pulda',args.pulda,args.work)
 qf,qi,qc=normalize('Qanda',q,args.work,args);uf,ui,uc=normalize('Pulda',u,args.work,args)
 assert qi['package']=='com.mathpresso.qanda' and ui['package']=='com.filledu.pulda2'
 collision={k:sorted(set(qi[k])&set(ui[k])) for k in ('activities','providers','services','receivers')}
 collision['shared_classes']=sorted(qc&uc)
 (args.work/'component-collisions.json').write_text(json.dumps(collision,indent=2))
 # Resource pool can now be generated; collision report must be reviewed before
 # Manifest merge or runtime component routing. Never silently discard a component.
 from pool import plan
 plan(qf,uf,args.work/'pool')
 print('POOL_GENERATED; runtime integration and independent final APK checks remain required.')
if __name__=='__main__':main()
