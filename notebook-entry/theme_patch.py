#!/usr/bin/env python3
"""Route the module entry Activity's inherited host theme to its own declared theme."""
import sys,re
from pathlib import Path
mode=sys.argv[1];p=Path(sys.argv[2]);s=p.read_text()
if mode=="runtime":
    old="PackageManager.GET_META_DATA);"
    assert s.count(old)==1
    s=s.replace(old,"PackageManager.GET_META_DATA | PackageManager.GET_ACTIVITIES);")
    s=s.replace("    static ApplicationInfo archiveInfo;","    static ApplicationInfo archiveInfo;\n    static int entryTheme;")
    old="archiveInfo=new ApplicationInfo(pi.applicationInfo);"
    assert old in s
    s=s.replace(old,old+'''
                if(pi.activities!=null)for(android.content.pm.ActivityInfo ai:pi.activities)
                    if(ENTRY.equals(ai.name))entryTheme=ai.getThemeResource();
                if(entryTheme==0)throw new IOException("module entry theme missing");
''')
    old="    static final class ModuleViewContext extends ContextWrapper {"
    assert old in s
    s=s.replace(old,'''    public static int resolveEntryTheme(int requested) {
        if(!isNotebook() || archiveInfo==null || entryTheme==0 || hostInfo==null)
            throw new IllegalStateException("Notebook theme configuration not prepared");
        if(requested==hostInfo.theme) {
            Log.i(TAG,"MODULE_ENTRY_THEME host=0x"+Integer.toHexString(requested)+" module=0x"+Integer.toHexString(entryTheme));
            return entryTheme;
        }
        return requested;
    }
'''+old)
elif mode=="activity":
    assert ".super Lomx;" in s
    assert not re.search(r"(?m)^\.method .*setTheme\(I\)V",s)
    s+="""
.method public setTheme(I)V
    .locals 0
    invoke-static {p1}, Lkr/reader/unified/NotebookRuntime;->resolveEntryTheme(I)I
    move-result p1
    invoke-super {p0, p1}, Lomx;->setTheme(I)V
    return-void
.end method
"""
else:raise ValueError(mode)
p.write_text(s)
print("NOTEBOOK_ENTRY_THEME_ROUTED",mode)
