"""Source-specific ownership inventory. No APK code or resource rewriting."""
import hashlib, io, json, pathlib, re, struct, sys, zipfile
source, out = map(pathlib.Path,sys.argv[1:3])
out.mkdir(parents=True,exist_ok=True)
EXPECTED={
 "pulda":("c77730b6a522087b5a9983508b11b6e0152e31cafac36cd4863d6045582eec1c",8386,2,{
 "base.apk":"16ca4a0070491e3a90b6ebf755fccfe7586f18646624b0eb150033eba12c9b4d",
 "split_config.arm64_v8a.apk":"66d8fb9afbe645896a17cc710fbfb186c4897cb16cc37695509456290008f3ed",
 "split_config.ko.apk":"9f6868a74fda7a0707d336698df9dbc65e6a0fea5d9615d70fcd9baf787895f7",
 "split_config.xxhdpi.apk":"0fa62ad6a6db155a294c81e95a76a16a87f655e6fd9aaedd5e1375d6415965fd"}),
 "qanda":("8f7ee14a1bb9b7ecc8c985feacca4d06685711a80af0b8ec5a83e9463f7a04fa",59242,6,{
 "base.apk":"aa230dfd84e58a261c822dc603ae5903f51335dc488d18686304c23f36b2004c",
 "split_config.arm64_v8a.apk":"5f2e4af228710e5e36a9ddbf59f05f1938d059cc5c962e25446ceeafaafdc98c",
 "split_config.xxhdpi.apk":"79955d20025d11b8f895e4f2bc74c7b5a000b396caa2e0cabaf53a7b51096c47"})}
def sha(b):return hashlib.sha256(b).hexdigest()
def dex_classes(d):
    assert d[:4]==b'dex\n' and len(d)>=112
    sn,so,tn,to,pn,po,fn,fo,mn,mo,cn,co=struct.unpack_from('<12I',d,56)
    def u(off):return struct.unpack_from('<I',d,off)[0]
    result=set()
    for i in range(cn):
        ti=u(co+32*i); assert ti<tn
        si=u(to+4*ti); assert si<sn
        p=u(so+4*si)
        while d[p]&128:p+=1
        p+=1
        desc=d[p:d.index(0,p)].decode('utf-8')
        assert desc.startswith('L') and desc.endswith(';'),desc
        result.add(desc[1:-1].replace('/','.'))
    assert len(result)==cn
    return result
sets={}; report={}
for owner,(bundlehash,count,ndex,parts) in EXPECTED.items():
    path=source/(owner.capitalize()+'.zip')
    with path.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==bundlehash
    dest=out/owner;dest.mkdir(exist_ok=True)
    classes=set();dex_count=0;abis=set()
    with zipfile.ZipFile(path) as z:
        assert set(z.namelist())==set(parts) and len(z.namelist())==len(parts)
        assert z.testzip() is None
        for part,h in parts.items():
            raw=z.read(part);assert sha(raw)==h,(owner,part)
            (dest/part).write_bytes(raw)
            with zipfile.ZipFile(io.BytesIO(raw)) as a:
                assert a.testzip() is None
                for n in a.namelist():
                    if re.fullmatch(r'classes\d*\.dex',n):
                        s=dex_classes(a.read(n));assert not classes&s
                        classes|=s;dex_count+=1
                    if n.startswith('lib/') and n.endswith('.so'):abis.add(n.split('/')[1])
    assert len(classes)==count and dex_count==ndex
    (dest/'classes.txt').write_text('\n'.join(sorted(classes))+'\n')
    (dest/'parts.txt').write_text(''.join(f'{part} {h}\n' for part,h in parts.items()))
    sets[owner]=classes
    report[owner]={'classes':len(classes),'dex':dex_count,'parts':parts,'abis':sorted(abis),'source_sha256':bundlehash}
common=sets['pulda']&sets['qanda']
assert len(common)==397
shared='androidx.appcompat.widget.ContentFrameLayout'
unique={'pulda':'io.flutter.BuildConfig','qanda':'com.mathpresso.ads.BuildConfig'}
assert shared in common
for owner in unique:assert unique[owner] in sets[owner] and unique[owner] not in sets[('qanda' if owner=='pulda' else 'pulda')]
report.update(overlapping_class_names=len(common),shared_probe=shared,unique_probe=unique,renamed_classes=0,original_ui_verified=False)
(out/'ownership-report.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
print('ORIGINAL_OWNERSHIP_INVENTORY_PASS',flush=True)
