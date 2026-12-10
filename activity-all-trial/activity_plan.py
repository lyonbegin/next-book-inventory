import json,sys,zipfile
from manifest_tools import parse
from pathlib import Path
apk,out,java=sys.argv[1:]
with zipfile.ZipFile(apk) as z:
    *_,nodes=parse(z.read('AndroidManifest.xml'))
app=next(a for _,t,tag,a in nodes if t==0x102 and tag=='application')
default=app['theme'][1]
activities={a['name']:(a.get('theme') or (1,default))[1] for _,t,tag,a in nodes if t==0x102 and tag=='activity'}
assert len(activities)==64
Path(out).write_text(json.dumps(activities,indent=2))
lines=['package kr.reader.unified;', 'final class EbookActivityRegistry {','    static boolean contains(String name) {','        switch(name) {']
lines+=['            case "'+n+'":' for n in activities]
lines+=['                return true;', '            default:return false;', '        }','    }','}']
Path(java).write_text('\n'.join(lines)+'\n')
