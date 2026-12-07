"""Private QA compatibility: declare the existing secondary resource package.
No resource values, executable DEX, manifests, or application protections changed.
"""
import hashlib,json,pathlib,struct,sys,zipfile
root=pathlib.Path(sys.argv[1]); evidence=pathlib.Path(sys.argv[2]);evidence.mkdir(parents=True,exist_ok=True)
src=root/'candidate-db.apk';out=root/'unsigned-theme.apk'
expected='4b55c61ddd37a6d7073e09ce36687838a66620497050eb5828b6bd5a735cc6f7'
assert hashlib.sha256(src.read_bytes()).hexdigest()==expected
u16=lambda b,p:struct.unpack_from('<H',b,p)[0]
u32=lambda b,p:struct.unpack_from('<I',b,p)[0]
def chunks(d,start,end):
    p=start
    while p<end:
        t,h,n=struct.unpack_from('<HHI',d,p)
        assert 8<=h<=n and p+n<=end
        yield p,t,h,n
        p+=n
    assert p==end
def sig(n):
    s=n.upper()
    return s.startswith('META-INF/') and (s.endswith(('.SF','.RSA','.DSA','.EC')) or s=='META-INF/MANIFEST.MF')
def patch(data):
    assert u16(data,0)==2 and u32(data,4)==len(data)
    h=u16(data,2)
    pkgs={}
    for p,t,ph,n in chunks(data,h,len(data)):
        if t==0x200:
            pid=u32(data,p+8)
            name=data[p+12:p+268].decode('utf-16le').split('\0')[0]
            pkgs[pid]=name
    assert pkgs=={0x7f:'mok.android',0x80:'com.kyobo.ebook.common.b2c'},pkgs
    # Android's DynamicRefTable resolves bag keys using the package map;
    # package 0x80 is not a built-in absolute package ID.
    name=pkgs[0x80].encode('utf-16le')
    assert len(name)<256
    entry=struct.pack('<I',0x80)+name.ljust(256,b'\0')
    library=struct.pack('<HHII',0x203,12,12+len(entry),1)+entry
    assert len(library)==272
    result=bytearray(data[:h]);report=[]
    for p,t,ph,n in chunks(data,h,len(data)):
        old=data[p:p+n]
        if t!=0x200:
            result.extend(old);continue
        pid=u32(old,8)
        assert pid in pkgs
        inner=list(chunks(old,ph,n))
        assert not any(ct==0x203 for _,ct,_,_ in inner),'unexpected existing map'
        new=bytearray(old)
        new.extend(library)
        struct.pack_into('<I',new,4,len(new))
        # All existing bytes except the package size field must be unchanged.
        assert new[:4]==old[:4] and new[8:len(old)]==old[8:]
        assert list(chunks(new,ph,len(new)))[-1]==(len(old),0x203,12,len(library))
        result.extend(new)
        report.append({'package':pkgs[pid],'package_id':hex(pid),'mapping':{'0x80':pkgs[0x80]},'added_bytes':len(library)})
    struct.pack_into('<I',result,4,len(result))
    assert len(result)==len(data)+544
    assert len(list(chunks(result,h,len(result))))==len(list(chunks(data,h,len(data))))
    return bytes(result),report
with zipfile.ZipFile(src) as a:
    raw=a.read('resources.arsc'); changed,report=patch(raw)
    with zipfile.ZipFile(out,'w') as b:
        for info in a.infolist():
            if sig(info.filename):continue
            b.writestr(info,changed if info.filename=='resources.arsc' else a.read(info))
with zipfile.ZipFile(src) as a,zipfile.ZipFile(out) as b:
    assert b.testzip() is None
    assert set(b.namelist())=={n for n in a.namelist() if not sig(n)}
    assert [n for n in b.namelist() if a.read(n)!=b.read(n)]==['resources.arsc']
res={'baseline_apk_sha256':expected,'resource_table_old_sha256':hashlib.sha256(raw).hexdigest(),'resource_table_new_sha256':hashlib.sha256(changed).hexdigest(),'package_mappings':report,'all_existing_resource_payloads_unchanged':True,'other_apk_payloads_unchanged':True,'runtime_verified':False}
(evidence/'theme-map.json').write_text(json.dumps(res,indent=2))
print('THEME_MAP_PATCH',json.dumps(res),flush=True)
