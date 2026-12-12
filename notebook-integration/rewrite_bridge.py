#!/usr/bin/env python3
from pathlib import Path
p=Path("work/src/ModuleActivityFactory.java")
s=p.read_text()
old="return original(cl).instantiateApplication(cl,n);"
assert s.count(old)==1
s=s.replace(old,'if (Application.getProcessName()!=null && Application.getProcessName().endsWith(":notebookprobe")) return new Application(); '+old)
p.write_text(s)
p=Path("work/src/FloatingSwitchMenu.java")
s=p.read_text()
old="choices.addView(store);choices.addView(ebook);panel.addView(choices);panel.addView(toggle);"
assert s.count(old)==1
s=s.replace(old,'Button notebook=button(activity,"노트북 진단");choices.addView(store);choices.addView(ebook);choices.addView(notebook);panel.addView(choices);panel.addView(toggle);notebook.setOnClickListener(v->launch(activity,"kr.reader.unified.NotebookProbeActivity",choices));')
p.write_text(s)
