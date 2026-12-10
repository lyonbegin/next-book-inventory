#!/usr/bin/env python3
import json,sys,zipfile
from pathlib import Path
from manifest_tools import parse
apk,outdir,report=sys.argv[1:]
with zipfile.ZipFile(apk) as z:*_,nodes=parse(z.read('AndroidManifest.xml'))
groups={k:[a['name'] for _,t,tag,a in nodes if t==0x102 and tag==k] for k in ('activity','service','receiver','provider')}
assert all(groups.values()) and 'testmungo.mok.android.ui.activity.intro.IntroActivity' in groups['activity']
def method(name,values):
 return ['    static boolean '+name+'(String name) {','        switch(name) {']+['            case "'+v+'":' for v in values]+['                return true;','            default:return false;','        }','    }']
Path(outdir).mkdir(parents=True,exist_ok=True)
Path(outdir,'StoreActivityRegistry.java').write_text('\n'.join(['package kr.reader.unified;','final class StoreActivityRegistry {']+method('contains',groups['activity'])+['}'])+'\n')
lines=['package kr.reader.unified;','final class StoreComponentRegistry {']
for k in ('service','receiver','provider'):lines+=method(k,groups[k])
Path(outdir,'StoreComponentRegistry.java').write_text('\n'.join(lines+['}'])+'\n')
Path(report).write_text(json.dumps(groups,indent=2))
