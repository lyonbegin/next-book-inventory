from pathlib import Path
import sys
p=Path(sys.argv[1])/'com/google/android/apps/labs/language/tailwind/MainActivityDev.smali'
s=p.read_text()
assert '.super Lomx;' in s
assert ' onPostResume()V' not in s
assert ' onCreate(Landroid/os/Bundle;)V' not in s
# Lomx.onCreate is final (DEX flags 0x14); use the inherited non-final FlutterFragmentActivity lifecycle instead.
assert ' getRenderMode()Lio/flutter/embedding/android/RenderMode;' not in s
s+='''
.method public onPostResume()V
    .locals 0
    invoke-super {p0}, Lomx;->onPostResume()V
    invoke-static {p0}, Lkr/reader/notebookvisual/NotebookVisualShell;->attach(Landroid/app/Activity;)V
    return-void
.end method

.method protected getRenderMode()Lio/flutter/embedding/android/RenderMode;
    .locals 1
    sget-object v0, Lio/flutter/embedding/android/RenderMode;->texture:Lio/flutter/embedding/android/RenderMode;
    return-object v0
.end method
'''
p.write_text(s)
print("PATCHED_UI_LIFECYCLE",p)
