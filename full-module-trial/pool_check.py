"""Merge a Millie XAPK and Welaaa APK onto the working Kyobo host. Verify with aapt2."""
import sys,json,subprocess,zipfile,contextlib,io,hashlib,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'unified-resource-trial'))
from merge_pool import plan, Table, U16, U32, module_archives

def pool(host,millie,willa,work,aapt):
    first,second=work/'millie',work/'willa'
    with contextlib.ExitStack() as stack:
        parts=module_archives(stack,millie,())
        tables={p.filename:Table(p.read('resources.arsc')) for p in parts if 'resources.arsc' in p.namelist()}
        base=tables[parts[0].filename]
        target=0x7f08023e
        assert target not in base.entries
        origins=[n for n,t in tables.items() if t.entries.get(target)=='exo_icon_fastforward']
        assert len(origins)==1,origins
        donors=set().union(*(set(t.entries) for t in tables.values()))
        oldrefs=set()
        for (t,c),(_,vals) in base.config.items():
            for i,v in vals.items():
                p=U16(v,0)
                if not U16(v,2)&1 and v[p+3]==1 and U32(v,p+4)==target:
                    oldrefs.add((0x7f000000|(t<<16)|i,c))
        assert oldrefs
    plan(host,millie,first,'ks_millie_','exo_icon_fastforward')
    def write_table(path,stage,previous):
        with zipfile.ZipFile(path,'w') as out:
            out.write(stage/'resources.arsc','resources.arsc')
            with zipfile.ZipFile(host) as src:
                out.writestr('AndroidManifest.xml',src.read('AndroidManifest.xml'))
                for n in src.namelist():
                    if n.startswith('res/'):out.writestr(n,src.read(n))
            for folder in previous+[stage]:
                with zipfile.ZipFile(folder/'store-res.zip') as src:
                    for n in src.namelist():out.writestr(n,src.read(n))
    write_table(work/'first.zip',first,[])
    plan(work/'first.zip',willa,second,'ks_welaaa_')
    write_table(work/'pool.zip',second,[first])
    def ids(stage):
        return {int(k,16):int(v,16) for k,v in json.loads((stage/'id-map.json').read_text()).items()}
    m,w=ids(first),ids(second)
    assert set(m)==donors and not set(m.values())&set(w.values())
    allres=Table((second/'resources.arsc').read_bytes())
    assert allres.entries[m[target]]=='ks_millie_exo_icon_fastforward'
    refs={}
    for rid,c in oldrefs:
        new=m[rid]
        v=allres.config[((new>>16)&255,c)][1][new&65535]
        assert v[U16(v,0)+3]==1 and U32(v,U16(v,0)+4)==m[target]
        refs[allres.entries[new]]=hex(new)
    def decode(*args):
        proc=subprocess.run([aapt,'dump',*args,work/'pool.zip'],capture_output=True,text=True,check=True)
        if proc.stderr.strip():raise ValueError(proc.stderr[:500])
        return proc.stdout
    output=decode('resources')
    assert 'resource '+hex(m[target])+' drawable/ks_millie_exo_icon_fastforward' in output
    with zipfile.ZipFile(work/'pool.zip') as check:
        files=set(check.namelist())
        assert len(files)==len(check.namelist()) and check.testzip() is None
        paths={s for s in allres.global_pool.names if s.startswith('res/')}
        assert not paths-files,list(paths-files)[:10]
        icons=[]
        for (t,c),(_,vals) in allres.config.items():
            if t!=((m[target]>>16)&255) or (m[target]&65535) not in vals:continue
            v=vals[m[target]&65535];p=U16(v,0)
            assert v[p+3]==3
            name=allres.global_pool.names[U32(v,p+4)]
            data=check.read(name)
            assert data
            if name.endswith('.xml'):
                dump=decode('xmltree','--file',name)
                assert 'E: vector' in dump
            icons.append(name)
        assert icons
    report=dict(host_sha256=hashlib.sha256(host.read_bytes()).hexdigest(),source=origins,old=hex(target),new=hex(m[target]),references=refs,icons=icons,
                millie_ids=len(m),willa_ids=len(w),total=len(allres.entries),missing_paths=0,all_paths=len(paths),independent_decode='aapt2 resources + icon xmltree',scope='static resource verification')
    (work/'verified.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report)
if __name__=='__main__':pool(*map(Path,sys.argv[1:]))
