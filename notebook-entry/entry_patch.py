#!/usr/bin/env python3
"""Add context hooks only; retain the verified visual shell and all other module code."""
from pathlib import Path
import sys, re, zipfile, hashlib
mode=sys.argv[1]
if mode=="smali":
    path=Path(sys.argv[2]); parent=sys.argv[3]
    s=path.read_text()
    assert '.super '+parent+';' in s
    assert not re.search(r'^\.method .*attachBaseContext\(',s,re.M)
    if path.name=="MainActivityDev.smali":
        assert "NotebookVisualShell;->attach" in s and "onPostResume()V" in s
    s+="""
.method protected attachBaseContext(Landroid/content/Context;)V
    .locals 0
    invoke-static {p1}, Lkr/reader/unified/NotebookRuntime;->wrap(Landroid/content/Context;)Landroid/content/Context;
    move-result-object p1
    invoke-super {p0, p1}, """+parent+""";->attachBaseContext(Landroid/content/Context;)V
    return-void
.end method
"""
    path.write_text(s)
elif mode=="flutter":
    path=Path(sys.argv[2]);s=path.read_text()
    pattern=r"(?ms)^(\.method [^\n]*\bgetApplicationInfo\(Landroid/content/Context;\)Landroid/content/pm/ApplicationInfo;\n)(.*?)^\.end method"
    m=re.search(pattern,s)
    assert m and " static " in m.group(1) and "Landroid/content/pm/PackageManager;->getApplicationInfo" in m.group(2)
    assert len(re.findall(pattern,s))==1
    # Only use the existing module's resource configuration. Installed identity remains unchanged.
    replacement=m.group(1)+"""    .locals 1
    invoke-virtual {p0}, Landroid/content/Context;->getApplicationInfo()Landroid/content/pm/ApplicationInfo;
    move-result-object v0
    return-object v0
.end method"""
    s=s[:m.start()]+replacement+s[m.end():]
    path.write_text(s)
    print("FLUTTER_CONFIG_GETTER_ROUTED")
elif mode=="gms-module-config":
    path=Path(sys.argv[2]);s=path.read_text()
    pattern=r"(?ms)^(\.method [^\n]*\bc\(Landroid/content/Context;I\)I\n)(.*?)^\.end method"
    matches=list(re.finditer(pattern,s))
    assert len(matches)==1
    m=matches[0];body=m.group(2)
    assert 'const-string v3, "com.google.android.gms.version"' in body
    assert "GooglePlayServicesIncorrectManifestValueException;" in body
    assert "GooglePlayServicesMissingManifestValueException;" in body
    call="invoke-virtual {v2, v3}, Landroid/os/Bundle;->getInt(Ljava/lang/String;)I"
    assert body.count(call)==1
    instructions=[l.strip() for l in body.splitlines() if l.strip() and l.strip()[0] not in ".:#"]
    callindex=instructions.index(call)
    assert instructions[callindex-1]=='const-string v3, "com.google.android.gms.version"',instructions[callindex-4:callindex+2]
    replacement="invoke-static {v2, v3}, Lkr/reader/unified/NotebookRuntime;->readModuleGmsVersion(Landroid/os/Bundle;Ljava/lang/String;)I"
    newbody=body.replace(call,replacement)
    assert newbody.replace(replacement,call)==body
    s=s[:m.start(2)]+newbody+s[m.end(2):]
    path.write_text(s)
    print("GMS_MODULE_MANIFEST_LOOKUP_ROUTED; validation and all other calls preserved")
elif mode=="base":
    src,out,c2,c5,c3=map(Path,sys.argv[2:])
    with zipfile.ZipFile(src) as a,zipfile.ZipFile(out,"w") as b:
        for i in a.infolist():
            n=i.filename
            if n=="stamp-cert-sha256" or re.match(r"^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$",n,re.I):continue
            b.writestr(i,c2.read_bytes() if n=="classes2.dex" else c3.read_bytes() if n=="classes3.dex" else c5.read_bytes() if n=="classes5.dex" else a.read(i))
    with zipfile.ZipFile(src) as a,zipfile.ZipFile(out) as b:
        changed=[n for n in b.namelist() if a.read(n)!=b.read(n)]
        assert sorted(changed)==["classes2.dex","classes3.dex","classes5.dex"],changed
        print("MODULE_DERIVATION_CHANGED",changed)
elif mode=="host":
    p=Path(sys.argv[2]);s=p.read_text()
    s=s.replace("return original(cl).instantiateClassLoader(cl,info);","NotebookRuntime.recordHost(info);return original(cl).instantiateClassLoader(cl,info);")
    s=s.replace("return original(cl).instantiateApplication(cl,n);","if(NotebookRuntime.isNotebook())return super.instantiateApplication(NotebookRuntime.prepare(),NotebookRuntime.APP);return original(cl).instantiateApplication(cl,n);")
    s=s.replace("return StoreActivityRegistry.contains(n)?super.instantiateActivity", "if(NotebookRuntime.isNotebook()&&NotebookRuntime.ENTRY.equals(n))return super.instantiateActivity(NotebookRuntime.prepare(),n,i);return StoreActivityRegistry.contains(n)?super.instantiateActivity")
    assert s.count("NotebookRuntime.")>=5
    p.write_text(s)
    p=Path(sys.argv[3]);s=p.read_text()
    old="choices.addView(store);choices.addView(ebook);panel.addView(choices);panel.addView(toggle);"
    assert old in s
    s=s.replace(old,'Button notebook=button(activity,"테스트 노트북");choices.addView(store);choices.addView(ebook);choices.addView(notebook);panel.addView(choices);panel.addView(toggle);notebook.setOnClickListener(v->launch(activity,NotebookRuntime.ENTRY,choices));')
    p.write_text(s)
elif mode=="manifest":
    p=Path(sys.argv[2]);s=p.read_text()
    s=s.replace('kr.reader.unified.NotebookProbeActivity','com.google.android.apps.labs.language.tailwind.MainActivityDev').replace(':notebookprobe',':notebook')
    # Test build: allow ADB direct start, but require the shell-held DUMP permission.
    s=s.replace('("exported",0x01010010,18,0),("process",0x01010011,3,":notebook")','("exported",0x01010010,18,0xffffffff),("process",0x01010011,3,":notebook"),("permission",0x01010006,3,"android.permission.DUMP")')
    s=s.replace('{"name":name,"exported":(18,0),"process":":notebook"}','{"name":name,"exported":(18,0xffffffff),"process":":notebook","permission":"android.permission.DUMP"}')
    assert "android.permission.DUMP" in s
    # Make Flutter's non-identity manifest configuration visible to Android PackageManager as well.
    marker='    insert=next(i for i,t,tag,a in hn if t==0x103 and tag=="application")'
    assert marker in s
    extra=r"""
    meta=[]
    meta_tag=idx("meta-data")
    conf=[
        ("io.flutter.embedding.engine.loader.FlutterLoader.flutter-assets-dir",3,"NotebookLM_prod.assets"),
        ("io.flutter.embedding.engine.loader.FlutterLoader.aot-shared-library-name",3,"libNotebookLM_prod_android_library_flutter_artifacts.so"),
        ("io.flutter.embedding.android.EnableImpeller",18,0),
    ]
    for key,typ,val in conf:
        assert not any(a.get("name")==key for _,_,_,a in hn)
        attrs=[]
        for attr,rid,kind,value in [("name",0x01010003,3,key),("value",0x01010024,typ,val)]:
            ai=idx(attr,rid);v=idx(value) if kind==3 else value
            attrs.append((rid,struct.pack("<IIIHBBI",ns,ai,v if kind==3 else NIL,8,0,kind,v)))
        payload=b"".join(x[1] for x in sorted(attrs))
        meta.append(struct.pack("<HHI",0x102,16,36+len(payload))+struct.pack("<IIIIHHHHHH",0,NIL,NIL,meta_tag,20,20,len(attrs),0,0,0)+payload)
        meta.append(struct.pack("<HHIIIII",0x103,16,24,0,NIL,NIL,meta_tag))
"""
    s=s.replace(marker,extra+marker)
    s=s.replace("out.extend([start,end])","out.extend([start,end]+meta)")
    s=s.replace("new[:j]+new[j+2:]==orig","new[:j]+new[j+8:]==orig")
    assert "new[j+8:]" in s
    p.write_text(s)
else:raise RuntimeError(mode)
