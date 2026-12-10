"""Route existing Activity context and theme to the module namespace."""
import json,pathlib,re,sys
root,plan,report=sys.argv[1:]; acts=json.loads(pathlib.Path(plan).read_text());out=[]
for name,theme in acts.items():
    files=list(pathlib.Path(root).glob('*/'+name.replace('.','/')+'.smali'))
    assert len(files)==1,(name,files)
    p=files[0];s=p.read_text();supercl=re.search(r'^\.super (L[^;]+;)$',s,re.M).group(1)
    assert not re.search(r'^\.method .*\b(?:attachBaseContext\(Landroid/content/Context;\)|setTheme\(I\))V$',s,re.M),name
    s+='\n.method protected attachBaseContext(Landroid/content/Context;)V\n    .locals 1\n    const v0, '+hex(theme)+'\n    invoke-static {p1,v0}, Lkr/reader/unified/StartupTrialBridge;->wrapEbookActivityContext(Landroid/content/Context;I)Landroid/content/Context;\n    move-result-object p1\n    invoke-super {p0, p1}, '+supercl+'->attachBaseContext(Landroid/content/Context;)V\n    return-void\n.end method\n'
    s+='\n.method public setTheme(I)V\n    .locals 1\n    const v0, '+hex(theme)+'\n    invoke-static {p1,v0}, Lkr/reader/unified/StartupTrialBridge;->mapEbookActivityTheme(II)I\n    move-result p1\n    invoke-super {p0, p1}, '+supercl+'->setTheme(I)V\n    return-void\n.end method\n'
    p.write_text(s);out.append({'name':name,'dex':p.relative_to(root).parts[0],'theme':hex(theme)})
pathlib.Path(report).write_text(json.dumps(out,indent=2))
