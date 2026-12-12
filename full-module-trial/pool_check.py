"""Merge Willa directly into the verified Kyobo host resource table."""
import sys, json, hashlib, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'unified-resource-trial'))
from merge_pool import plan, Table

def pool(host,willa,work,aapt):
    stage=work/'willa'
    plan(host,willa,stage,'ks_welaaa_','google_app_id')
    mapping=json.loads((stage/'id-map.json').read_text())
    table=Table((stage/'resources.arsc').read_bytes())
    probe=json.loads((stage/'pool-report.json').read_text())['probe_id']
    assert table.entries[int(probe,16)]=='ks_welaaa_google_app_id'
    with zipfile.ZipFile(host) as base, zipfile.ZipFile(stage/'store-res.zip') as resources:
        files=set(base.namelist())|set(resources.namelist())
        paths={name for name in table.global_pool.names if name.startswith('res/')}
        assert not paths-files, sorted(paths-files)[:10]
    def digest(path):
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    report=dict(host_sha256=digest(host),willa_sha256=digest(willa),new=probe,
                willa_ids=len(mapping),total=len(table.entries),all_paths=len(paths),missing_paths=0)
    (work/'verified.json').write_text(json.dumps(report,indent=2))
    print(report)
if __name__=='__main__':pool(*map(Path,sys.argv[1:]))
