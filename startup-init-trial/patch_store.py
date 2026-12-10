#!/usr/bin/env python3
import argparse,hashlib,json,pathlib,re,zipfile
p=argparse.ArgumentParser();p.add_argument('--smali',type=pathlib.Path,required=True);p.add_argument('--report',type=pathlib.Path,required=True);a=p.parse_args()
target='testmungo/mok/android/common/MainApplication.smali'
matches=list(a.smali.rglob(target))
assert len(matches)==1,matches
f=matches[0];s=f.read_text();m=re.search(r'^\.method\s+[^\n]*\bonCreate\(\)V\n(.*?)^\.end method',s,re.M|re.S)
assert m, target
body=m.group(1)
hook='    invoke-static/range {p0 .. p0}, Lkr/reader/unified/StartupTrialBridge;->afterStoreOnCreate(Landroid/app/Application;)V\n'
body2,count=re.subn(r'(?m)^([ \t]*return-void[ \t]*)$',lambda m:hook+m.group(0),body)
assert count>0
out=s[:m.start(1)]+body2+s[m.end(1):];f.write_text(out)
a.report.write_text(json.dumps({'changed_class':target,'method':'onCreate()V','return_hooks':count,'scope':'one static invocation before normal returns; no branch changes; original launcher, resources and permissions unchanged'},indent=2))
print('Patched',f,'normal returns',count)
