"""Merge two verified resource packages into a resource-only QA archive.
Preserve package IDs and global string values; never modify security metadata.
This is not an APK and does not imply runtime/resource-loader compatibility.
"""
import pathlib,struct,sys,zipfile,hashlib,json,ast,collections
root=pathlib.Path(sys.argv[1])
U16=lambda b,p:struct.unpack_from('<H',b,p)[0]
U32=lambda b,p:struct.unpack_from('<I',b,p)[0]
def put(b,p,v):struct.pack_into('<I',b,p,v)
def chunks(b,start,end):
    p=start
    while p<end:
        t,h,s=struct.unpack_from('<HHI',b,p)
        assert h>=8 and s>=h and p+s<=end,(hex(t),p,h,s,end)
        yield t,h,s,p
        p+=s
    assert p==end
def align(b):return b+b'\0'*((-len(b))%4)
def unpack_pool(b):
    t,h,s=struct.unpack_from('<HHI',b,0)
    assert t==1 and h==28 and s==len(b)
    n,ns,flags,ss,st=struct.unpack_from('<5I',b,8)
    utf8=bool(flags&256)
    def length(p,short):
        a=b[p] if short else U16(b,p); w=1 if short else 2
        flag=128 if short else 32768
        if a&flag:return ((a&(flag-1))<<(8 if short else 16))|(b[p+w] if short else U16(b,p+w)),p+2*w
        return a,p+w
    strings=[]
    for i in range(n):
        p=ss+U32(b,h+4*i)
        l,p=length(p,utf8)
        if utf8:
            l,p=length(p,True)
            value=b[p:p+l].replace(b'\xc0\x80',b'\0').decode('utf8','surrogatepass')
        else:value=b[p:p+2*l].decode('utf-16le','surrogatepass')
        strings.append(value)
    styles={}
    assert ns<=n
    for i in range(ns):
        offset=U32(b,h+4*n+4*i)
        if offset==0xffffffff:continue
        assert st and st+offset<len(b)
        p=st+offset; spans=[]
        while True:
            name=U32(b,p)
            if name==0xffffffff:break
            assert p+12<=len(b) and name<n
            spans.append((name,U32(b,p+4),U32(b,p+8)));p+=12
        styles[i]=spans
    return strings,styles
def make_pool(strings,styles):
    data=bytearray(); offsets=[]
    for value in strings:
        offsets.append(len(data))
        raw=value.encode('utf-16le','surrogatepass'); n=len(raw)//2
        if n>=0x8000:data.extend(struct.pack('<HH',(n>>16)|0x8000,n&65535))
        else:data.extend(struct.pack('<H',n))
        data.extend(raw+b'\0\0')
    data=align(bytes(data)); n=len(strings)
    styledata=bytearray(); so=[]
    ns=max(styles,default=-1)+1
    for i in range(ns):
        if i not in styles:so.append(0xffffffff);continue
        so.append(len(styledata))
        for span in styles[i]:styledata.extend(struct.pack('<III',*span))
        styledata.extend(b'\xff'*12)
    ss=28+4*(n+ns); st=ss+len(data) if ns else 0
    total=ss+len(data)+len(styledata)
    return struct.pack('<HHI5I',1,28,total,n,ns,0,ss,st)+struct.pack('<'+'I'*(n+ns),*(offsets+so))+data+styledata
def table(b):
    assert U16(b,0)==2 and U32(b,4)==len(b) and U16(b,2)==12
    c=list(chunks(b,12,len(b)))
    assert all(t in (1,0x200) for t,h,s,p in c),[hex(t) for t,h,s,p in c]
    pools=[b[p:p+s] for t,h,s,p in c if t==1]
    packages=[b[p:p+s] for t,h,s,p in c if t==0x200]
    assert len(pools)==len(packages)==U32(b,8)==1
    return pools[0],packages[0]
def rewrite_pkg(pkg,shift,pool_len):
    b=bytearray(pkg); stats=collections.Counter()
    def value(p):
        assert p+8<=len(b) and U16(b,p)==8
        if b[p+3]==3:
            index=U32(b,p+4); assert index<pool_len
            put(b,p+4,index+shift);stats['strings']+=1
    for t,h,s,p in chunks(b,U16(b,2),len(b)):
        if t!=0x201:
            assert t in (1,0x202,0x203,0x204,0x205,0x206),hex(t)
            continue
        flags=b[p+9];count=U32(b,p+12);start=U32(b,p+16)
        assert not flags&~3,flags
        if flags&1:offs=[4*U16(b,p+h+4*i+2) for i in range(count)]
        elif flags&2:offs=[4*x for i in range(count) if (x:=U16(b,p+h+2*i))!=0xffff]
        else:offs=[x for i in range(count) if (x:=U32(b,p+h+4*i))!=0xffffffff]
        for off in sorted(set(offs)):
            e=p+start+off; assert e+8<=p+s
            ef=U16(b,e+2);size=U16(b,e)
            stats['configured_entries']+=1
            if ef&8:
                assert not ef&1
                if ef>>8==3:
                    index=U32(b,e+4);assert index<pool_len
                    put(b,e+4,index+shift);stats['compact_strings']+=1
            elif ef&1:
                assert size>=16
                n=U32(b,e+12);assert e+size+12*n<=p+s
                for i in range(n):value(e+size+12*i+4)
            else:
                assert size>=8 and e+size+8<=p+s
                value(e+size)
    return bytes(b),dict(stats)
src=ast.parse(pathlib.Path('airbnb-zaritalk-ci/prepare_inputs.py').read_text())
src.body=[n for n in src.body if isinstance(n,(ast.Import,ast.ImportFrom,ast.FunctionDef))]
ns={};exec(compile(src,'resource_parser','exec'),ns)
with zipfile.ZipFile(root/'airbnb.apk') as a,zipfile.ZipFile(root/'zaritalk-resource-candidate.apk') as z:
    ab=a.read('resources.arsc');zb=z.read('resources.arsc')
    ap,ak=table(ab);zp,zk=table(zb)
    assert U32(ak,8)==0x7f and U32(zk,8)==0x80
    av,astyles=unpack_pool(ap);zv,zstyles=unpack_pool(zp)
    ar={n:a.read(n) for n in a.namelist() if n.startswith('res/') and not n.endswith('/')}
    zr={n:z.read(n) for n in z.namelist() if n.startswith('res/') and not n.endswith('/')}
    renamed={}
    for name,raw in zr.items():
        if name in ar and ar[name]!=raw:
            new='res/zt_relocated/'+name[4:]
            assert new not in ar and new not in zr
            renamed[name]=new
    # Relocate only colliding paths in the second package's global value pool.
    zz=[renamed.get(v,v) for v in zv]
    styles=dict(astyles)
    for k,spans in zstyles.items():
        styles[len(av)+k]=[(len(av)+name,first,last) for name,first,last in spans]
    pool=make_pool(av+zz,styles)
    assert unpack_pool(pool)==(av+zz,styles)
    zk2,stats=rewrite_pkg(zk,len(av),len(zv))
    merged=struct.pack('<HHII',2,12,12+len(pool)+len(ak)+len(zk2),2)+pool+ak+zk2
    expected=ns['entries'](ab)|ns['entries'](zb)
    actual=ns['entries'](merged)
    assert len(expected)==30663 and actual==expected,(len(actual),len(expected))
    out=root/'merged-resource-candidate.zip'
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as w:
        w.writestr('resources.arsc',merged)
        for name,raw in ar.items():w.writestr(name,raw)
        for name,raw in zr.items():
            target=renamed.get(name,name)
            if target not in ar:w.writestr(target,raw)
            else:assert ar[target]==raw
    with zipfile.ZipFile(out) as w:
        assert w.testzip() is None and len(w.namelist())==len(set(w.namelist()))
        for name,raw in ar.items():assert w.read(name)==raw
        for name,raw in zr.items():assert w.read(renamed.get(name,name))==raw
        # Every path value pointing at a known source resource file exists in output.
        for v in av+zz:
            if v in ar or v in zr or v in renamed.values():assert v in w.namelist(),v
    report={'resource_ids':len(actual),'package_ids':['0x7f','0x80'],'airbnb_resource_files':len(ar),'zaritalk_resource_files':len(zr),'relocated_path_collisions':renamed,'global_string_counts':[len(av),len(zv)],'rewritten_string_values':stats,'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'scope':'resource-only archive; no manifest, code, native libs or installation; runtime resolution unverified'}
    (root/'merged-resource-report.json').write_text(json.dumps(report,indent=2))
    print('MERGED_RESOURCE_TABLE_VERIFIED',len(actual), 'paths_relocated',len(renamed),'string_values',stats,flush=True)
