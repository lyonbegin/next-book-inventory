"""Build a registry of original runtime components; never include unknown classes."""
import json,sys,zipfile
from pathlib import Path
from manifest_tools import parse
apk,out,java=sys.argv[1:]
with zipfile.ZipFile(apk) as z:
    *_,nodes=parse(z.read('AndroidManifest.xml'))
groups={k:[a['name'] for _,t,tag,a in nodes if t==0x102 and tag==k] for k in ('service','receiver','provider')}
assert len(groups['service'])==18 and len(groups['receiver'])==14 and len(groups['provider'])==4
Path(out).write_text(json.dumps(groups,indent=2))
lines=['package kr.reader.unified;', 'final class EbookComponentRegistry {']
for k,names in groups.items():
    lines+=['    static boolean '+k+'(String name) {','        switch(name) {']
    lines+=['            case "'+n+'":' for n in names]
    lines+=['                return true;', '            default:return false;', '        }','    }']
lines+=['}']
Path(java).write_text('\n'.join(lines)+'\n')
