#!/usr/bin/env python3
"""Incremental private QA build from the exact previously verified QA candidate.
Only the three ebook WorkManager database filename constants are changed.
No application validation, schema, migration, or protection logic is removed.
"""
import collections, hashlib, json, pathlib, re, subprocess, sys, zipfile
root=pathlib.Path(sys.argv[1])
evidence=pathlib.Path(sys.argv[2])
evidence.mkdir(parents=True,exist_ok=True)
apk=root/'candidate.apk'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(apk)=='c3cdc7523743e94a5dab69750fe7a8f751afff952c82c821b5c46316eaa46311'
# The known baseline is authenticated by the full APK digest above.
expected={'Lhitel/kyobopair/ebook/androidx/work/impl/E;':2,'Lhitel/kyobopair/ebook/androidx/work/impl/WorkDatabase$a;':1}
old='androidx.work.workdb'
new='androidx.work.workdb.ebook'
rx=re.compile(r'(^\s*const-string(?:/jumbo)?\s+[vp]\d+,\s*)"androidx\.work\.workdb"(\s*(?:#.*)?$)',re.M)
with zipfile.ZipFile(apk) as z:
    (root/'original-classes5.dex').write_bytes(z.read('classes5.dex'))
def tool(jar,*args):
    subprocess.run(['java','-Xmx2500m','-jar',str(root/jar),*map(str,args)],check=True)
src=root/'db-smali'
tool('baksmali.jar','disassemble','--api',34,'--jobs',2,'--output',src,root/'original-classes5.dex')
seen=collections.Counter()
before={}
def descriptor(t):
    for line in t.splitlines():
        if line.startswith('.class '):
            d=line.rsplit(' ',1)[-1]
            assert d.startswith('L') and d.endswith(';'),('invalid descriptor',line)
            return d
    raise ValueError('missing class declaration')

for p in sorted(src.rglob('*.smali')):
    text=p.read_text(encoding='utf-8')
    d=descriptor(text)
    assert d not in before
    before[d]=hashlib.sha256(text.encode()).hexdigest()
    if old not in text:continue
    t,n=rx.subn(lambda m:m[1]+'"'+new+'"'+m[2],text)
    assert old not in t.replace(new,''),('unclassified database name reference',d)
    if n:
        assert d in expected
        seen[d]+=n
        p.write_text(t,encoding='utf-8')
assert dict(seen)==expected,(dict(seen),expected)
print('DB_PATCH_SITES',json.dumps(dict(seen)),flush=True)
newdex=root/'patched-classes5.dex'
tool('smali.jar','assemble','--api',34,'--jobs',2,'--output',newdex,src)
check=root/'db-smali-check'
tool('baksmali.jar','disassemble','--api',34,'--jobs',2,'--output',check,newdex)
after={};newsites=collections.Counter()
for p in check.rglob('*.smali'):
    t=p.read_text(encoding='utf-8');d=descriptor(t)
    assert d not in after
    assert old not in t.replace(new,''),('old database name remains',d)
    n=t.count('"'+new+'"')
    if n:newsites[d]+=n
    # Compare normalized changed text back to the baseline.
    normalized=t.replace('"'+new+'"','"'+old+'"') if d in expected else t
    after[d]=hashlib.sha256(normalized.encode()).hexdigest()
assert set(before)==set(after)
assert dict(newsites)==expected
diff=sorted(d for d in before if before[d]!=after[d])
report={'baseline_apk_sha256':sha(apk),'original_dex_sha256':sha(root/'original-classes5.dex'),'patched_dex_sha256':sha(newdex),'class_count':len(before),'db_sites':dict(newsites),'non_filename_roundtrip_text_differences':diff,'runtime_verified':False}
(evidence/'db-incremental.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2),flush=True)
# Reject unexpected text differences rather than silently accepting changes.
assert not diff,('unexpected normalized Smali differences',len(diff),diff[:20])
# Preserve every original QA payload entry except the one newly compiled DEX.
# The original QA signing block is not a ZIP entry; the new package will receive
# its own private QA signature, verified separately.
def signature_entry(n):
    u=n.upper()
    return u.startswith('META-INF/') and (u.endswith(('.SF','.RSA','.DSA','.EC')) or u=='META-INF/MANIFEST.MF')
with zipfile.ZipFile(apk) as oldzip,zipfile.ZipFile(root/'unsigned-db.apk','w') as out:
    assert len(oldzip.namelist())==len(set(oldzip.namelist()))
    for info in oldzip.infolist():
        if signature_entry(info.filename):continue
        data=newdex.read_bytes() if info.filename=='classes5.dex' else oldzip.read(info)
        out.writestr(info,data)
with zipfile.ZipFile(apk) as a,zipfile.ZipFile(root/'unsigned-db.apk') as b:
    assert b.testzip() is None
    assert set(b.namelist())=={n for n in a.namelist() if not signature_entry(n)}
    assert [n for n in b.namelist() if a.read(n)!=b.read(n)]==['classes5.dex']
print('INCREMENTAL_PAYLOAD_VERIFIED',flush=True)
