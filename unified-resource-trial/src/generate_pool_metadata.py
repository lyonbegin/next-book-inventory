import json,sys
from pathlib import Path
from manifest_tools import parse
pool,out=map(Path,sys.argv[1:])
a=next(a for _,t,tag,a in parse((pool/'store-manifest.xml').read_bytes())[-1] if t==0x102 and tag=='application')
def rid(name):
 v=a[name];assert v[0]==1;return hex(v[1])
label=a['label'];assert isinstance(label,str)
probe=json.loads((pool/'pool-report.json').read_text())['probe_id']
(out/'StorePoolMetadata.java').write_text('package kr.reader.unified;\nfinal class StorePoolMetadata {\n static final int THEME='+rid('theme')+';\n static final int ICON='+rid('icon')+';\n static final int PROBE='+probe+';\n static final String LABEL='+json.dumps(label,ensure_ascii=True)+';\n}\n')
