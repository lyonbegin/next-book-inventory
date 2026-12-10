#!/usr/bin/env python3
"""Add non-secret PDF initialization diagnostics to classes6.dex only."""
import pathlib, sys, re, json
root=pathlib.Path(sys.argv[1])
p=root/'udk/android/reader/pdf/PDF.smali'
s=p.read_text()
pattern=r'(?m)^\.method private initLib\(Ludk/android/reader/pdf/InitializeEnvironment;Z\)I\n[\s\S]*?^\.end method'
m=re.search(pattern,s)
assert m, 'PDF.initLib not found'
b=m.group()
call='    invoke-direct/range {v2 .. v9}, Ludk/android/reader/pdf/PDF;->init(Landroid/content/Context;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;ZZZ)[I'
assert b.count(call)==1
b=b.replace(call,'    invoke-static/range {v3 .. v6}, Ltestebook/diag/ReaderTrace;->before(Landroid/content/Context;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V\n\n'+call)
pat=r'('+re.escape(call)+r'[\s\S]*?    move-result-object p2\n)'
b,n=re.subn(pat,r'\1\n    invoke-static {p2}, Ltestebook/diag/ReaderTrace;->after([I)V\n',b,count=1)
assert n==1
p.write_text(s[:m.start()]+b+s[m.end():])
h=root/'testebook/diag/ReaderTrace.smali'
h.parent.mkdir(parents=True,exist_ok=True)
assert not h.exists()
h.write_text('''.class public final Ltestebook/diag/ReaderTrace;
.super Ljava/lang/Object;

.method private static mark(Ljava/lang/String;)V
    .locals 1
    const-string v0, "ReaderTrace"
    invoke-static {v0,p0}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I
    return-void
.end method

.method private static path(Ljava/lang/String;Ljava/lang/String;)V
    .locals 4
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {v0,p0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    if-nez p1, :present
    const-string v1, " null"
    invoke-virtual {v0,v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    goto :log
    :present
    new-instance v1, Ljava/io/File;
    invoke-direct {v1,p1}, Ljava/io/File;-><init>(Ljava/lang/String;)V
    const-string v2, " exists="
    invoke-virtual {v0,v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v1}, Ljava/io/File;->exists()Z
    move-result v3
    invoke-virtual {v0,v3}, Ljava/lang/StringBuilder;->append(Z)Ljava/lang/StringBuilder;
    const-string v2, " directory="
    invoke-virtual {v0,v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v1}, Ljava/io/File;->isDirectory()Z
    move-result v3
    invoke-virtual {v0,v3}, Ljava/lang/StringBuilder;->append(Z)Ljava/lang/StringBuilder;
    const-string v2, " readable="
    invoke-virtual {v0,v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v1}, Ljava/io/File;->canRead()Z
    move-result v3
    invoke-virtual {v0,v3}, Ljava/lang/StringBuilder;->append(Z)Ljava/lang/StringBuilder;
    const-string v2, " writable="
    invoke-virtual {v0,v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v1}, Ljava/io/File;->canWrite()Z
    move-result v3
    invoke-virtual {v0,v3}, Ljava/lang/StringBuilder;->append(Z)Ljava/lang/StringBuilder;
    :log
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Ltestebook/diag/ReaderTrace;->mark(Ljava/lang/String;)V
    return-void
.end method

.method public static before(Landroid/content/Context;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V
    .locals 2
    :try_start
    const-string v0, "PDF_INIT_ENTER"
    invoke-static {v0}, Ltestebook/diag/ReaderTrace;->mark(Ljava/lang/String;)V
    if-eqz p0, :ctx_null
    invoke-virtual {p0}, Landroid/content/Context;->getPackageName()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Ltestebook/diag/ReaderTrace;->mark(Ljava/lang/String;)V
    goto :paths
    :ctx_null
    const-string v0, "context null"
    invoke-static {v0}, Ltestebook/diag/ReaderTrace;->mark(Ljava/lang/String;)V
    :paths
    const-string v0, "temp"
    invoke-static {v0,p1}, Ltestebook/diag/ReaderTrace;->path(Ljava/lang/String;Ljava/lang/String;)V
    const-string v0, "fonts"
    invoke-static {v0,p2}, Ltestebook/diag/ReaderTrace;->path(Ljava/lang/String;Ljava/lang/String;)V
    const-string v0, "config"
    invoke-static {v0,p3}, Ltestebook/diag/ReaderTrace;->path(Ljava/lang/String;Ljava/lang/String;)V
    const-string v0, "PDF_NATIVE_CALL"
    invoke-static {v0}, Ltestebook/diag/ReaderTrace;->mark(Ljava/lang/String;)V
    :try_end
    .catch Ljava/lang/Exception; {:try_start .. :try_end} :caught
    return-void
    :caught
    move-exception v1
    const-string v0, "PDF_DIAGNOSTIC_EXCEPTION"
    invoke-static {v0}, Ltestebook/diag/ReaderTrace;->mark(Ljava/lang/String;)V
    return-void
.end method

.method public static after([I)V
    .locals 1
    const-string v0, "PDF_NATIVE_RETURN"
    invoke-static {v0}, Ltestebook/diag/ReaderTrace;->mark(Ljava/lang/String;)V
    return-void
.end method
''')
pathlib.Path(sys.argv[2]).write_text(json.dumps({'modified':['udk/android/reader/pdf/PDF.smali','testebook/diag/ReaderTrace.smali'],'scope':'diagnostics only; native call and arguments unchanged'},indent=2))
