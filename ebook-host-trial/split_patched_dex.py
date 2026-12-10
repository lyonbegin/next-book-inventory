#!/usr/bin/env python3
import json,shutil,sys
from pathlib import Path
root,report=map(Path,sys.argv[1:]);target=root/'classes3';target.mkdir(exist_ok=True)
rows=json.loads(report.read_text());moved=[]
for rel in sorted({row['file'] for row in rows}):
 src=root/rel
 if not src.exists():continue
 parts=Path(rel).parts;assert parts[0] in ('classes','classes2')
 dst=target.joinpath(*parts[1:]);dst.parent.mkdir(parents=True,exist_ok=True)
 shutil.move(src,dst);moved.append({'from':rel,'to':str(dst.relative_to(root))})
assert moved
report.with_name('store-dex-split.json').write_text(json.dumps(moved,indent=2))
