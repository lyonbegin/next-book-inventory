"""Independent AAPT2 text inventories and Apktool XML assertions."""
import json,re,sys,zipfile,io
from pathlib import Path
from xml.etree import ElementTree as ET
ev,apk=map(Path,sys.argv[1:3])
def resources(p):
 result={}
 for line in p.read_text().splitlines():
  m=re.match(r'^\s*resource\s+(0x[0-9a-fA-F]{8})\s+(\S+)',line)
  if m:result[int(m[1],16)]=m[2]
 return result
e=resources(ev/'ebook-resource-dump.txt');s=resources(ev/'store-resource-dump.txt');u=resources(ev/'unified-resource-dump.txt')
m={int(k,16):int(v,16) for k,v in json.loads((ev/'id-map.json').read_text()).items()}
expected={m[k]:v.split('/')[0]+'/ks_store_'+v.split('/',1)[1] for k,v in s.items()}
assert len(e)==12366 and len(s)==3972,(len(e),len(s))
assert set(m)==set(s)
assert all(u.get(k)==v for k,v in e.items()),[(hex(k),v,u.get(k)) for k,v in e.items() if u.get(k)!=v][:10]
assert all(u.get(k)==v for k,v in expected.items()),[(hex(k),v,u.get(k)) for k,v in expected.items() if u.get(k)!=v][:10]
assert len(u)==len(e)+len(s)
assert not set(e)&set(m.values()) and not set(m)&set(m.values())
with zipfile.ZipFile(apk) as z:
 with zipfile.ZipFile(io.BytesIO(z.read('assets/modules/store/base.apk'))) as inner:
  assert 'resources.arsc' not in inner.namelist() and not any(n.startswith(('res/','assets/')) for n in inner.namelist())
 assert 'assets/ks_store_FingerPush.properties' in z.namelist()
 assert len([n for n in z.namelist() if n.startswith('res/') and not n.endswith('/') and '/ks_store_' in n])==888
result={'aapt2_host_ids':len(e),'aapt2_store_ids':len(s),'aapt2_unified_ids':len(u),'id_name_mapping_match':True,'nested_resource_table_absent':True}
if '--apktool' in sys.argv:
 x={int(v.attrib['id'],16):v.attrib['type']+'/'+v.attrib['name'] for v in ET.parse(ev/'apktool-public.xml').getroot() if v.tag=='public'}
 assert all(x.get(k)==v for k,v in u.items()),[(hex(k),v,x.get(k)) for k,v in u.items() if x.get(k)!=v][:10]
 result['apktool_public_ids']=len(x)
(ev/'independent-pool-validation.json').write_text(json.dumps(result,indent=2));print(result)
