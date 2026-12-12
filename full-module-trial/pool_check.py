"""Merge a Millie XAPK and Welaaa APK onto the working Kyobo host. Verify with aapt2."""
import sys,json,subprocess,zipfile,contextlib,io,hashlib,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'unified-resource-trial'))
from merge_pool import plan, Table, U16, U32, module_archives

def pool(host,willa,work,aapt):
    stage=work/'willa'
    plan(host,willa,stage,'ks_welaaa_','google_app_id')
    with zipfile.ZipFile(work/'pool.zip','w') as out:
        out.write(stage/'resources.arsc','resources.arsc')
        with zipfile.ZipFile(host) as src:
            out.writestr('AndroidManifest.xml',src.read('AndroidManifest.xml'))
            for n in src.namelist():
                if n.startswith('res/'):out.writestr(n,src.read(n))
        with zipfile.ZipFile(stage/'store-res.zip') as src:
            for n in src.namelist():out.writestr(n,src.read(n))
    table=Table((stage/'resources.arsc').read_bytes())
    ids=json.loads((stage/'id-map.json').read_text())
    assert not any('ks_millie_' in name for name in table.entries.values())
    with zipfile.ZipFile(work/'pool.zip') as check:
        names=set(check.namelist())
        paths={n for n in table.global_pool.names if n.startswith('res/')}
        assert not paths-names and len(names)==len(check.namelist()) and check.testzip() is None
    proc=subprocess.run([aapt,'dump','resources',work/'pool.zip'],capture_output=True,text=True,check=True)
    assert not proc.stderr.strip() and 'ks_welaaa_google_app_id' in proc.stdout
    report=dict(host_sha256=hashlib.sha256(host.read_bytes()).hexdigest(),willa_ids=len(ids),total=len(table.entries),missing_paths=0,all_paths=len(paths),scope='static resource verification')
    (work/'verified.json').write_text(json.dumps(report,indent=2)+'\n')
    print('THREE_RESOURCE_POOL',report,flush=True)
if __name__=='__main__':pool(*map(Path,sys.argv[1:]))
