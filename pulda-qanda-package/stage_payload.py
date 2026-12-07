"""Stage real Pulda/Qanda payloads for integration, never silently resolve differing bytes.
Run only on the private GitHub QA runner. An assembled staging tree is not an installable APK.
"""
import collections, hashlib, io, json, pathlib, re, shutil, sys, zipfile

root, out, dex_dir, link_report = map(pathlib.Path, sys.argv[1:5])
out.mkdir(parents=True, exist_ok=True)
expected = {
    'Pulda': 'c77730b6a522087b5a9983508b11b6e0152e31cafac36cd4863d6045582eec1c',
    'Qanda': '8f7ee14a1bb9b7ecc8c985feacca4d06685711a80af0b8ec5a83e9463f7a04fa',
}
expected_dex = {
    'Pulda': ['709d14f5abd73bcb688f8623f72f55f375e69c41129da2fc29431aa57ca00d1a','5f8046ef3896ab6167d7862c26cc42b19ec91c85667d23ab0ab9957b6fa48923'],
    'Qanda': ['bf75432d85c242eb72681f4e3130f4352ffdfc835e2cf142a2eafce6d8cd0e92','7aa26c41146717ba63b952f34fd452800a9062f330066066dda2ebd7eba81b36','539725641bdb45f7934039a400f647e337d0a281e448e35169d28f148b89362b','44691c2191c9c1fc36148e953a608127474fc4c7c6581cc4fd530b7cd4bae5f8','c73edf778f6a68d0e38c4fa4f25e6049993b559d312e4715b8de732667d5ebd6','a8081aa158918fc2e641de48c95890325ab0206e51aeb5428407e1620cd85bed'],
}
def digest(data): return hashlib.sha256(data).hexdigest()
def filehash(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def safe_name(n):
    p=pathlib.PurePosixPath(n)
    assert not p.is_absolute() and '..' not in p.parts and '\\' not in n and p.parts, n
    return p
def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)
    return digest(data)

report=json.loads(link_report.read_text())
assert report['compiled_classes']==67628 and report['compiled_duplicate_classes']==0
assert len(report['groups'])==8 and len(list(dex_dir.glob('classes*.dex')))==8
for g in report['groups']:
    assert filehash(dex_dir/g['output_dex'])==g['output_sha256']
    dest=out/'payload'/g['output_dex']
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(dex_dir/g['output_dex'],dest)
print('DEX_CHECKPOINT_VERIFIED',flush=True)
index={}
metadata={}
for app, sha in expected.items():
    archive=root/(app+'.zip')
    assert filehash(archive)==sha, f'{app} input hash mismatch'
    entries={}
    observed=[]
    with zipfile.ZipFile(archive) as outer:
        assert outer.testzip() is None
        for info in outer.infolist():
            if info.is_dir(): continue
            assert safe_name(info.filename).name==info.filename and info.filename.endswith('.apk')
            with zipfile.ZipFile(io.BytesIO(outer.read(info))) as apk:
                assert apk.testzip() is None
                for i in apk.infolist():
                    if i.is_dir(): continue
                    n=str(safe_name(i.filename))
                    if re.fullmatch(r'classes\d*\.dex',n):
                        observed.append((n,digest(apk.read(i))))
                    elif n.startswith(('assets/','lib/','res/')):
                        data=apk.read(i)
                        assert n not in entries, f'intra-module duplicate {app}: {n}'
                        path=out/'original'/app/n
                        entries[n]={'sha256':save(path,data),'split':info.filename,'size':len(data)}
                    elif n in ('AndroidManifest.xml','resources.arsc'):
                        save(out/'tables'/app/info.filename/n,apk.read(i))
    assert [h for n,h in sorted(observed,key=lambda x: int(re.search(r'\d+',x[0]).group()) if re.search(r'\d+',x[0]) else 1)]==expected_dex[app], app
    index[app]=entries
    metadata[app]={'sha256':sha,'entries':len(entries),'dex':len(observed)}
    print('ORIGINAL_INPUT_VERIFIED',app,len(entries),flush=True)

common=set(index['Pulda'])&set(index['Qanda'])
different=sorted(n for n in common if index['Pulda'][n]['sha256']!=index['Qanda'][n]['sha256'])
identical=sorted(common-set(different))
staged=[]
for n in sorted(set(index['Pulda'])|set(index['Qanda'])):
    # Binary XML and ARSC require a consistent relink, including split configurations.
    # Never put original res paths into the final payload without the merged table.
    if n.startswith('res/') or n in different:
        continue
    app='Pulda' if n in index['Pulda'] else 'Qanda'
    source=out/'original'/app/n
    dest=out/'payload'/n
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,dest)
    staged.append(n)
result={'originals':metadata,'source_index':index,'different_collisions':different,'identical_collisions':identical,
        'staged_assets_and_native':staged,'dex_checkpoint_verified':True,
        'merged_resource_table_verified':False,'merged_manifest_verified':False,
        'apk_built':False,'installation_gate':'BLOCKED_RESOURCE_AND_MANIFEST_RELINK'}
(out/'package-report.json').write_text(json.dumps(result,indent=2))
print(json.dumps({k:result[k] for k in ('originals','dex_checkpoint_verified','installation_gate')},indent=2))
print('DIFFERENT_RESOURCE_PATHS',sum(n.startswith('res/') for n in different))
print('STAGED_NON_CONFLICTING_PAYLOAD_FILES',len(staged))
