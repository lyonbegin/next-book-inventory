"""Prepare actual, hash-pinned original base capsules and a class ownership index.
No original code is rewritten. Loading probes do not initialize original classes.
"""
import collections, hashlib, json, pathlib, re, shutil, struct, sys, zipfile
root=pathlib.Path(sys.argv[1])
src=root/'tv-baseline-inputs'
out=root/'tv-isolation-build'
assets=out/'assets'
assets.mkdir(parents=True,exist_ok=True)
specs=[
 ('tradingview','TradingView.apk','efe883a251ce9ef7d19fbe9838b176e43fe2ce35eba4ac8d6f8554fa216f1118',8,75013,'com.tradingview.tradingviewapp.TradingViewApp',['base__abi']),
 ('kiwoom_s','default.apk','a8ff7bc206ccccff5089226632c7865c9b7120fe7dc244b38502b0d424e0e04a',6,41135,'com.kiwoom.App',['base__abi','base__density']),
 ('kiwoom_global','S.apk','3fc95acaeb726bfe0a25c8c55d6d5b1ce0bcda0bb8f3eefeb848a2b9ee26f799',3,15977,'com.daou.herosw.App',[])]
def dex_defs(data):
    def u32(p):return struct.unpack_from('<I',data,p)[0]
    def string(i):
        p=u32(u32(60)+i*4)
        while data[p]&128:p+=1
        p+=1
        return data[p:data.index(b'\0',p)].replace(b'\xc0\x80',b'\0').decode('utf8','surrogatepass')
    def typ(i):return string(u32(u32(68)+i*4))
    assert data[:4]==b'dex\n'
    out={}
    for i in range(u32(96)):
        off=u32(100)+i*32
        d=typ(u32(off))
        superid=u32(off+8)
        out[d]=(typ(superid) if superid!=0xffffffff else '',u32(off+12),u32(off+4))
    return out
def java(d):return d[1:-1].replace('/','.')
all_defs={}
rows=[]
for owner,name,sha,n_dex,n_cls,app,missing in specs:
    path=src/name
    with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==sha,owner
    owned={}
    with zipfile.ZipFile(path) as z:
        dex=[n for n in z.namelist() if re.fullmatch(r'classes[0-9]*\.dex',n)]
        assert len(dex)==n_dex
        for n in dex:
            defs=dex_defs(z.read(n))
            assert not owned.keys()&defs.keys(),owner
            owned.update(defs)
        native=[n for n in z.namelist() if n.startswith('lib/') and n.endswith('.so')]
    assert len(owned)==n_cls,owner
    assert 'L'+app.replace('.','/')+';' in owned
    all_defs[owner]=owned
    folder=assets/owner
    folder.mkdir(exist_ok=True)
    shutil.copyfile(path,folder/'base.apk')
    (folder/'base.sha256').write_text(sha+'\n')
    (folder/'classes.txt').write_text('\n'.join(sorted(map(java,owned)))+'\n',encoding='utf8',errors='surrogatepass')
    row={'owner':owner,'sha256':sha,'classes':n_cls,'dex':n_dex,'application':app,'known_missing_split_types':missing,'native_so':len(native),'original_bytes_preserved':True,'original_startup_verified':False}
    rows.append(row)
    print('ORIGINAL_CAPSULE_PREPARED',json.dumps(row),flush=True)
# Probe a real collision without running original static initializers, constructors or app logic.
# Restrict to ordinary classes directly extending Object, no interfaces, no android/java platform namespaces.
def eligible(d,defs):
    sup,iface,flags=defs[d]
    return sup=='Ljava/lang/Object;' and not iface and not flags&0x2600 and not d.startswith(('Landroid/','Ljava/','Ljavax/','Ldalvik/','Lsun/')) and re.fullmatch(r'L[a-zA-Z0-9_$/]+;',d)
owners=list(all_defs)
shared=set.intersection(*(set(v) for v in all_defs.values()))
shared=sorted(d for d in shared if all(eligible(d,v) for v in all_defs.values()))
common=shared[0] if shared else None
for row in rows:
    owner=row['owner']; defs=all_defs[owner]
    other=set().union(*(set(v) for k,v in all_defs.items() if k!=owner))
    own=common or next((d for d in sorted(defs) if d in other and eligible(d,defs)),None)
    if not own:raise RuntimeError('No appropriate original collision probe: '+owner)
    foreign=next((d for d in sorted(other-set(defs)) if not d.startswith(('Landroid/','Ljava/','Ljavax/','Ldalvik/','Lsun/')) and re.fullmatch(r'L[a-zA-Z0-9_$/]+;',d)),None)
    if not foreign:raise RuntimeError('No sibling-exclusive class to test: '+owner)
    (assets/owner/'probe.txt').write_text(java(own)+'\n'+java(foreign)+'\n'+row['application']+'\n')
    row['probe']=java(own);row['foreign_probe']=java(foreign)
summary={'modules':rows,'total_classes':sum(r['classes'] for r in rows),'common_probe':java(common) if common else None,'scope':'original base class loading only, no initialization, no original UI, no JNI execution, no auth changes'}
(out/'inventory.json').write_text(json.dumps(summary,indent=2))
print('CAPSULE_INVENTORY',json.dumps(summary),flush=True)
