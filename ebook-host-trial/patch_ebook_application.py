#!/usr/bin/env python3
import json,re,sys
from pathlib import Path
root,report=sys.argv[1:]
files=list(Path(root).rglob('com/kyobo/ebook/common/b2c/B2CApplication.smali'));assert len(files)==1,files
p=files[0];s=p.read_text();superclass=re.search(r'^\.super L([^;]+);$',s,re.M).group(1)
assert not re.search(r'^\.method .*\battachBaseContext\(',s,re.M)
assert not re.search(r'^\.method .*\bonCreate\(\)V',s,re.M)
s+='''
.method protected attachBaseContext(Landroid/content/Context;)V
    .locals 0
    invoke-static/range {p0 .. p1}, Lkr/reader/unified/StartupTrialBridge;->beforeEbookAttach(Landroid/app/Application;Landroid/content/Context;)V
    invoke-super/range {p0 .. p1}, L%s;->attachBaseContext(Landroid/content/Context;)V
    return-void
.end method

.method public onCreate()V
    .locals 0
    invoke-static/range {p0 .. p0}, Lkr/reader/unified/StartupTrialBridge;->beforeEbookOnCreate(Landroid/app/Application;)V
    invoke-super/range {p0 .. p0}, L%s;->onCreate()V
    invoke-static/range {p0 .. p0}, Lkr/reader/unified/StartupTrialBridge;->afterEbookOnCreate(Landroid/app/Application;)V
    return-void
.end method
'''%(superclass,superclass)
p.write_text(s);Path(report).write_text(json.dumps({'file':str(p.relative_to(root)),'super':superclass,'added_methods':['attachBaseContext','onCreate']},indent=2))
