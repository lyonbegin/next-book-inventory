"""Prepare the module before Android instantiates its providers."""
import json,re,sys
from pathlib import Path
root,report=sys.argv[1:]
files=list(Path(root).rglob('testmungo/mok/android/common/MainApplication.smali'))
assert len(files)==1
p=files[0];s=p.read_text()
m=re.search(r'^\.method [^\n]*\battachBaseContext\(Landroid/content/Context;\)V\n(.*?)^\.end method',s,re.M|re.S)
assert m
hook='    invoke-static/range {p0 .. p0}, Lkr/reader/unified/StartupTrialBridge;->afterStoreAttach(Landroid/app/Application;)V\n'
body,n=re.subn(r'(?m)^([ \t]*return-void[ \t]*)$',lambda m:hook+m.group(0),m.group(1))
assert n>0
p.write_text(s[:m.start(1)]+body+s[m.end(1):])
Path(report).write_text(json.dumps({'file':str(p),'method':'attachBaseContext','return_hooks':n},indent=2))
