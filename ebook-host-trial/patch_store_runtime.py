#!/usr/bin/env python3
import json,re,sys
from pathlib import Path
root,plan,report=map(Path,sys.argv[1:]);groups=json.loads(plan.read_text());changed=[]
def locate(name):
 f=list(root.glob('*/'+name.replace('.','/')+'.smali'));assert len(f)==1,(name,f);return f[0]
def sup(s):return re.search(r'^\.super L([^;]+);$',s,re.M).group(1)
for name in groups['activity']:
 p=locate(name);s=p.read_text()
 if not re.search(r'^\.method .*\battachBaseContext\(',s,re.M):
  s+='\n.method protected attachBaseContext(Landroid/content/Context;)V\n    .locals 1\n    const v0, 0x0\n    invoke-static {p1, v0}, Lkr/reader/unified/StartupTrialBridge;->wrapStoreActivityContext(Landroid/content/Context;I)Landroid/content/Context;\n    move-result-object p1\n    invoke-super/range {p0 .. p1}, L'+sup(s)+';->attachBaseContext(Landroid/content/Context;)V\n    return-void\n.end method\n'
  p.write_text(s);changed.append({'kind':'activity','file':str(p.relative_to(root))})
for name in groups['service']:
 p=locate(name);s=p.read_text()
 if re.search(r'^\.method .*\battachBaseContext\(',s,re.M):continue
 s+='\n.method protected attachBaseContext(Landroid/content/Context;)V\n    .locals 0\n    invoke-static/range {p1 .. p1}, Lkr/reader/unified/StartupTrialBridge;->wrapStoreComponentContext(Landroid/content/Context;)Landroid/content/Context;\n    move-result-object p1\n    invoke-super/range {p0 .. p1}, L'+sup(s)+';->attachBaseContext(Landroid/content/Context;)V\n    return-void\n.end method\n'
 p.write_text(s);changed.append({'kind':'service','file':str(p.relative_to(root))})
patched=set()
for name in groups['receiver']:
 p=locate(name)
 while True:
  s=p.read_text();m=re.search(r'^\.method [^\n]*\bonReceive\(Landroid/content/Context;Landroid/content/Intent;\)V\n(.*?)^\.end method',s,re.M|re.S)
  if m:break
  p=locate(sup(s).replace('/','.'))
 if p in patched:continue
 q=re.search(r'^    (?![.#:\s])\S+.*$',m.group(1),re.M);assert q,(name,p)
 at=m.start(1)+q.start();hook='    invoke-static/range {p1 .. p1}, Lkr/reader/unified/StartupTrialBridge;->wrapStoreComponentContext(Landroid/content/Context;)Landroid/content/Context;\n    move-result-object p1\n\n'
 p.write_text(s[:at]+hook+s[at:]);patched.add(p);changed.append({'kind':'receiver','file':str(p.relative_to(root))})
for name in groups['provider']:
 p=locate(name);s=p.read_text();m=re.search(r'^\.method [^\n]*\battachInfo\(Landroid/content/Context;Landroid/content/pm/ProviderInfo;\)V\n(.*?)^\.end method',s,re.M|re.S)
 hook='    invoke-static/range {p1 .. p1}, Lkr/reader/unified/StartupTrialBridge;->wrapStoreProviderContext(Landroid/content/Context;)Landroid/content/Context;\n    move-result-object p1\n\n'
 if m:
  q=re.search(r'^    (?![.#:\s])\S+.*$',m.group(1),re.M);assert q
  at=m.start(1)+q.start();s=s[:at]+hook+s[at:]
 else:s+='\n.method public attachInfo(Landroid/content/Context;Landroid/content/pm/ProviderInfo;)V\n    .locals 0\n'+hook+'    invoke-super/range {p0 .. p2}, L'+sup(s)+';->attachInfo(Landroid/content/Context;Landroid/content/pm/ProviderInfo;)V\n    return-void\n.end method\n'
 p.write_text(s);changed.append({'kind':'provider','file':str(p.relative_to(root))})
# Route store Activity.getApplication() calls to the actual store Application.
for p in root.rglob('*.smali'):
 s=p.read_text();n=s.count('Landroid/app/Activity;->getApplication()Landroid/app/Application;')
 if n:
  s=s.replace('invoke-virtual {p0}, Landroid/app/Activity;->getApplication()Landroid/app/Application;','invoke-static {p0}, Lkr/reader/unified/StartupTrialBridge;->storeActivityApplication(Landroid/app/Activity;)Landroid/app/Application;')
  p.write_text(s);changed.append({'kind':'application-access','file':str(p.relative_to(root)),'count':n})
# The outer eBook must retain its original legacy Glide metadata.  The relocated
# store Glide parser must ignore that foreign key, just as it did in its own APK.
p=locate('testmungo.com.bumptech.glide.b');s=p.read_text()
needle='''    check-cast v7, Ljava/lang/String;\n\n    const-string v11, "GlideModule"'''
replacement='''    check-cast v7, Ljava/lang/String;\n\n    const-string v11, "testmungo."\n\n    invoke-virtual {v7, v11}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z\n\n    move-result v11\n\n    if-eqz v11, :goto_75\n\n    const-string v11, "GlideModule"'''
assert s.count(needle)==1
p.write_text(s.replace(needle,replacement));changed.append({'kind':'glide-metadata-isolation','file':str(p.relative_to(root))})
report.write_text(json.dumps(changed,indent=2))
