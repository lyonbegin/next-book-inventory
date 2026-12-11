import collections,json,pathlib,re,sys,zipfile
from loguru import logger
logger.remove()
from androguard.core.dex import DEX
from androguard.core.apk import APK
root=pathlib.Path('work');ev=pathlib.Path('evidence')
mapping={int(k,16):int(v,16) for k,v in json.loads((root/'id-map.json').read_text()).items()}
new_ids=set(mapping.values())
a=APK(str(root/'new.apk'));arsc=a.get_android_resources()
packages=arsc.get_packages_names();assert packages==['com.kyobo.ebook.common.b2c'],packages
from xml.etree import ElementTree as ET
pub=arsc.get_public_resources(packages[0]);(ev/'androguard-public.xml').write_bytes(pub)
ids={int(x.attrib['id'],16):x.attrib['name'] for x in ET.fromstring(pub) if x.tag=='public'}
assert len(ids)==16338 and all(ids[i].startswith('ks_store_') for i in mapping.values())
def scan(p):
 classes=set();calls=collections.Counter();old=[];new=0;methods=0
 with zipfile.ZipFile(p) as z:
  for n in z.namelist():
   if not re.fullmatch(r'classes\d*\.dex',n):continue
   dex=DEX(z.read(n))
   for c in dex.get_classes():
    cl=c.get_name();classes.add(cl)
    for m in c.get_methods():
     methods+=1
     if not m.get_code():continue
     for ins in m.get_instructions():
      op=ins.get_name()
      if op.startswith('invoke'):
       line=ins.get_output()
       for name in ['getIdentifier','getResourceEntryName','getResourceName','storeResourceIdentifier','storeResourceEntryName','storeResourceName']:
        if '->'+name+'(' in line:calls[name]+=1
      if op.startswith('const') and not op.startswith(('const-string','const-class','const-method','const-wide')):
       for x in ins.get_literals():
        if not isinstance(x,int):continue
        x&=0xffffffff
        if x in mapping:old.append({'class':cl,'method':m.get_name(),'instruction':ins.get_output()})
        if x in new_ids:new+=1
   del dex
 return classes,calls,old,new,methods
before=scan(root/'old-store.apk');after=scan(root/'new-store.apk')
report={'resource_package':packages,'resource_ids':len(ids),'before_store_classes':len(before[0]),'after_store_classes':len(after[0]),'missing_store_classes':sorted(before[0]-after[0]),'before_methods':before[4],'after_methods':after[4],'before_name_calls':before[1],'after_name_calls':after[1],'old_id_const_literals_before':len(before[2]),'old_id_const_literals_after':len(after[2]),'old_id_samples_after':after[2][:20],'new_id_const_literals_after':after[3]}
(ev/'androguard-final.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
assert not report['missing_store_classes'] and not after[2]
assert after[1]['storeResourceIdentifier']==36 and after[1]['getIdentifier']==0
