#!/usr/bin/env python3
"""Connect only the existing module entry Activity's base Context and theme."""
import sys,pathlib,re,json
p=pathlib.Path(sys.argv[1])/'com/kyobo/ebook/common/b2c/ui/mainV3/activity/MainV3Activity.smali'
s=p.read_text()
supercl=re.search(r'^\.super (L[^;]+;)$',s,re.M).group(1)
assert not re.search(r'^\.method .*\battachBaseContext\(Landroid/content/Context;\)V$',s,re.M)
assert not re.search(r'^\.method .*\bsetTheme\(I\)V$',s,re.M)
s+='\n.method protected attachBaseContext(Landroid/content/Context;)V\n    .locals 0\n    invoke-static {p1}, Lkr/reader/unified/StartupTrialBridge;->wrapEbookActivityContext(Landroid/content/Context;)Landroid/content/Context;\n    move-result-object p1\n    invoke-super {p0, p1}, '+supercl+'->attachBaseContext(Landroid/content/Context;)V\n    return-void\n.end method\n'
s+='\n.method public setTheme(I)V\n    .locals 0\n    invoke-static {p1}, Lkr/reader/unified/StartupTrialBridge;->mapEbookActivityTheme(I)I\n    move-result p1\n    invoke-super {p0, p1}, '+supercl+'->setTheme(I)V\n    return-void\n.end method\n'
p.write_text(s)
pathlib.Path(sys.argv[2]).write_text(json.dumps({'class':str(p),'added_methods':['attachBaseContext(Context)','setTheme(int)'],'original_methods_unchanged':True},indent=2))
