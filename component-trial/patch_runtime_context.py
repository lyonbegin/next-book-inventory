"""Wrap framework-delivered contexts at service and broadcast entry points only."""
import json,re,sys
from pathlib import Path
root,plan,report=sys.argv[1:]
root=Path(root);groups=json.loads(Path(plan).read_text());out=[]
def locate(name):
    files=list(root.glob('*/'+name.replace('.','/')+'.smali'))
    assert len(files)==1,(name,files)
    return files[0]
def super_name(s):
    return re.search(r'^\.super L([^;]+);$',s,re.M).group(1)
def record(p,kind):
    out.append({'file':str(p.relative_to(root)),'kind':kind})
for name in groups['service']:
    p=locate(name);s=p.read_text()
    assert not re.search(r'^\.method .*\battachBaseContext\(Landroid/content/Context;\)V$',s,re.M),name
    sc=super_name(s)
    s+='\n.method protected attachBaseContext(Landroid/content/Context;)V\n    .locals 0\n    invoke-static/range {p1 .. p1}, Lkr/reader/unified/StartupTrialBridge;->wrapEbookComponentContext(Landroid/content/Context;)Landroid/content/Context;\n    move-result-object p1\n    invoke-super/range {p0 .. p1}, L'+sc+';->attachBaseContext(Landroid/content/Context;)V\n    return-void\n.end method\n'
    p.write_text(s);record(p,'service')
# Some receivers inherit the framework callback. Locate the actual definition once.
patched=set()
for name in groups['receiver']:
    p=locate(name)
    while True:
        s=p.read_text()
        m=re.search(r'^\.method [^\n]*\bonReceive\(Landroid/content/Context;Landroid/content/Intent;\)V\n(.*?)^\.end method',s,re.M|re.S)
        if m:break
        p=locate(super_name(s).replace('/','.'))
    if p in patched:continue
    body=m.group(1)
    # Insert ahead of the first executable instruction, retaining parameter metadata.
    match=re.search(r'^    (?![.#:\s])\S+.*$',body,re.M)
    assert match,(name,p)
    at=m.start(1)+match.start()
    snippet='    invoke-static/range {p1 .. p1}, Lkr/reader/unified/StartupTrialBridge;->wrapEbookComponentContext(Landroid/content/Context;)Landroid/content/Context;\n    move-result-object p1\n\n'
    p.write_text(s[:at]+snippet+s[at:]);patched.add(p);record(p,'receiver')
# Providers run during the framework's installContentProviders phase, before onCreate.
for name in groups['provider']:
    p=locate(name);s=p.read_text()
    m=re.search(r'^\.method [^\n]*\battachInfo\(Landroid/content/Context;Landroid/content/pm/ProviderInfo;\)V\n(.*?)^\.end method',s,re.M|re.S)
    hook='    invoke-static/range {p1 .. p1}, Lkr/reader/unified/StartupTrialBridge;->wrapEbookProviderContext(Landroid/content/Context;)Landroid/content/Context;\n    move-result-object p1\n\n'
    if m:
        body=m.group(1);match=re.search(r'^    (?![.#:\s])\S+.*$',body,re.M)
        assert match,(name,p)
        at=m.start(1)+match.start();s=s[:at]+hook+s[at:]
    else:
        sc=super_name(s)
        s+='\n.method public attachInfo(Landroid/content/Context;Landroid/content/pm/ProviderInfo;)V\n    .locals 0\n'+hook+'    invoke-super/range {p0 .. p2}, L'+sc+';->attachInfo(Landroid/content/Context;Landroid/content/pm/ProviderInfo;)V\n    return-void\n.end method\n'
    p.write_text(s);record(p,'provider')
# Preserve the existing FileProvider path rules, resolving metadata from its own APK.
p=locate('androidx.core.content.FileProvider');s=p.read_text()
m=re.search(r'^\.method [^\n]*\be\(Landroid/content/Context;Ljava/lang/String;Landroid/content/pm/ProviderInfo;I\)Landroid/content/res/XmlResourceParser;\n(.*?)^\.end method',s,re.M|re.S)
assert m
b=m.group(1)
b,n=re.subn(r'(?m)^    invoke-virtual(?:/range)? \{[^}]+\}, Landroid/content/pm/(?:ProviderInfo|PackageItemInfo);->loadXmlMetaData\(Landroid/content/pm/PackageManager;Ljava/lang/String;\)Landroid/content/res/XmlResourceParser;$','    invoke-static {}, Lkr/reader/unified/StartupTrialBridge;->ebookFileProviderXml()Landroid/content/res/XmlResourceParser;',b)
assert n==1,('FileProvider metadata lookup',n)
s=s[:m.start(1)]+b+s[m.end(1):]
m=re.search(r'^\.method [^\n]*\bh\(Landroid/content/Context;Ljava/lang/String;Ljava/io/File;\)Landroid/net/Uri;\n(.*?)^\.end method',s,re.M|re.S)
assert m
match=re.search(r'^    (?![.#:\s])\S+.*$',m.group(1),re.M);assert match
at=m.start(1)+match.start()
s=s[:at]+'    invoke-static/range {p0 .. p1}, Lkr/reader/unified/StartupTrialBridge;->ebookFileProviderAuthority(Landroid/content/Context;Ljava/lang/String;)Ljava/lang/String;\n    move-result-object p1\n\n'+s[at:]
p.write_text(s);record(p,'provider-path-namespace')
Path(report).write_text(json.dumps(out,indent=2))
