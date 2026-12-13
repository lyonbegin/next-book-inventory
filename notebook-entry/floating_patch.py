#!/usr/bin/env python3
"""Retain the existing switch panel and expose it in all three module contexts."""
import re, sys
from pathlib import Path
mode=sys.argv[1];p=Path(sys.argv[2]);s=p.read_text()
if mode=="activity":
    matches=list(re.finditer(r"(?ms)^(\.method [^\n]*\bonPostResume\(\)V\n)(.*?)^\.end method",s))
    assert len(matches)==1
    m=matches[0];body=m.group(2)
    lines=body.splitlines(keepends=True)
    targets=[i for i,l in enumerate(lines) if "invoke-static" in l and "NotebookVisualShell;->attach" in l]
    assert len(targets)==1,targets
    lines.insert(targets[0]+1,"    invoke-static {p0}, Lkr/reader/unified/NotebookRuntime;->attachFloatingMenu(Landroid/app/Activity;)V\n")
    s=s[:m.start(2)]+"".join(lines)+s[m.end(2):]
elif mode=="runtime":
    old="    static final class ModuleViewContext extends ContextWrapper {"
    assert s.count(old)==1
    s=s.replace(old,'''    public static void attachFloatingMenu(android.app.Activity a) {
        if(!isNotebook() || !ENTRY.equals(a.getClass().getName())) return;
        a.getWindow().getDecorView().post(() -> {
            if(!a.isFinishing() && !a.isDestroyed()) FloatingSwitchMenu.attach(a);
        });
    }
'''+old)
elif mode=="menu":
    old='if (!STORE.equals(activity.getClass().getName())&&!EBOOK.equals(activity.getClass().getName())) return;'
    assert s.count(old)==1
    s=s.replace(old,'''String current=activity.getClass().getName();
        if (!NotebookRuntime.ENTRY.equals(current)
                && !current.startsWith("testmungo.mok.android.ui.activity.")
                && !current.startsWith("com.kyobo.ebook.common.b2c.ui.")) return;''')
    assert 'button(activity,"테스트 노트북")' in s
    s=s.replace('Log.i(TAG,"FLOAT_MENU_TOGGLED");','Log.i(TAG,"FLOAT_MENU_TOGGLED from="+current);')
    s=s.replace('Log.i(TAG,"FLOAT_MENU_CLICK "+cls);','Log.i(TAG,"FLOAT_MENU_CLICK from="+a.getClass().getName()+" to="+cls);')
else: raise ValueError(mode)
p.write_text(s)
print("THREE_MODULE_FLOAT_MENU_ROUTED",mode)
