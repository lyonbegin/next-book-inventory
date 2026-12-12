import zipfile,hashlib,re
from pathlib import Path
p=Path('work/unsigned/base.apk')
temp=p.with_suffix('.new')
with zipfile.ZipFile(p) as a,zipfile.ZipFile(temp,'w') as b:
    names=a.namelist()
    assert 'classes5.dex' not in names
    for info in a.infolist():
        data=Path('work/classes2-visual.dex').read_bytes() if info.filename=='classes2.dex' else a.read(info)
        b.writestr(info,data)
    b.write('work/helper/classes.dex','classes5.dex',compress_type=zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(p) as a,zipfile.ZipFile(temp) as b:
    assert b.testzip() is None
    assert set(a.namelist())^set(b.namelist())=={'classes5.dex'}
    diff=[n for n in a.namelist() if a.read(n)!=b.read(n)]
    assert diff==['classes2.dex'], diff
    print('VISUAL_DEX_ONLY',diff,'added classes5.dex')
temp.replace(p)
