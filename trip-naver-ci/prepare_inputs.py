"""Extract original DEX and regenerate the resource index from verified private release XAPKs."""
import pathlib,sys,hashlib,zipfile,re,struct,io
root=pathlib.Path(sys.argv[1])
def u16(b,p):return struct.unpack_from('<H',b,p)[0]
def u32(b,p):return struct.unpack_from('<I',b,p)[0]
def chunks(b,start,end):
    p=start
    while p<end:
        t,h,s=struct.unpack_from('<HHI',b,p)
        assert h>=8 and s>=h and p+s<=end
        yield t,h,s,p
        p+=s
    assert p==end
def strings(b,p):
    t,h,s=struct.unpack_from('<HHI',b,p);assert t==1
    n,_,f,o=struct.unpack_from('<4I',b,p+8)
    def length(q,utf8):
        a=b[q] if utf8 else u16(b,q);step=1 if utf8 else 2;flag=128 if utf8 else 32768
        return (((a&(flag-1))<<(8 if utf8 else 16))|(b[q+step] if utf8 else u16(b,q+step)),q+2*step) if a&flag else (a,q+step)
    out=[]
    for i in range(n):
        q=p+o+u32(b,p+h+4*i);count,q=length(q,bool(f&256))
        if f&256:
            count,q=length(q,True);out.append(b[q:q+count].replace(b'\xc0\x80',b'\0').decode('utf8','surrogatepass'))
        else:out.append(b[q:q+2*count].decode('utf-16le','surrogatepass'))
    return out
def entries(b):
    out={}
    for t,h,s,p in chunks(b,u16(b,2),u32(b,4)):
        if t!=0x200:continue
        pkg=u32(b,p+8);types=strings(b,p+u32(b,p+268));keys=strings(b,p+u32(b,p+276));offset=u32(b,p+284) if h>=288 else 0
        for tt,hh,ss,q in chunks(b,p+h,p+s):
            if tt!=0x201:continue
            tid=b[q+8];flags=b[q+9];count=u32(b,q+12);start=u32(b,q+16)
            if flags&1:items=((u16(b,q+hh+4*i),4*u16(b,q+hh+4*i+2)) for i in range(count))
            elif flags&2:items=((i,4*v) for i in range(count) if (v:=u16(b,q+hh+2*i))!=0xffff)
            else:items=((i,v) for i in range(count) if (v:=u32(b,q+hh+4*i))!=0xffffffff)
            for idx,off in items:
                pos=q+start+off;assert pos+8<=q+ss
                ef=u16(b,pos+2);key=u16(b,pos) if ef&8 else u32(b,pos+4)
                name=(types[tid-1],keys[key]);rid=(pkg<<24)|((tid+offset)<<16)|idx
                assert out.get(rid,name)==name
                out[rid]=name
    return out
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4<<20),b''):h.update(b)
    return h.hexdigest()
specs=[
 ('trip','ctrip.english.apk',11,'8920fa56c174a17eb365db40846ad2244d32f643659c5774aedb4b5cc5c75a0f'),
 ('naver','com.nhn.android.nmap.apk',40,'4985a3914c54f11133c3ee29ce1f6cd8d10e5be49d0733439e601430dd4d0637')]
naver={}
for module,base,count,h in specs:
    p=root/(module+'.xapk')
    assert sha(p)==h, f'Original SHA mismatch: {module}'
    with zipfile.ZipFile(p) as z:
        with zipfile.ZipFile(io.BytesIO(z.read(base))) as a,zipfile.ZipFile(root/(module+'.apk'),'w',zipfile.ZIP_STORED) as out:
            names=[n for n in a.namelist() if re.fullmatch(r'classes[0-9]*\.dex',n)]
            assert len(names)==count and set(names)=={'classes.dex',*(f'classes{i}.dex' for i in range(2,count+1))}
            for n in names:out.writestr(n,a.read(n))
        if module=='naver':
            for n in z.namelist():
                if n.endswith('.apk'):
                    with zipfile.ZipFile(io.BytesIO(z.read(n))) as a:
                        if 'resources.arsc' in a.namelist():
                            t=entries(a.read('resources.arsc'))
                            assert all(naver.get(k,v)==v for k,v in t.items())
                            naver.update(t)
    print('ORIGINAL_VERIFIED',module,count,flush=True)
assert len(naver)==35674 and all(k>>24==0x7f for k in naver)
tsv=''.join(f'{(k+0x1000000):08x}\t{t}\t{n}\n' for k,(t,n) in sorted(naver.items())).encode()
assert hashlib.sha256(tsv).hexdigest()=='a660a80fc6beb1f5d1d7b42e00d5aa816e9f0e1f4888375ccc1336fc8b746442'
with zipfile.ZipFile(root/'resource-index.zip','w',zipfile.ZIP_DEFLATED) as z:z.writestr('resource-index.tsv',tsv)
print('INPUTS_VERIFIED 51 DEX, 35674 NAVER resource identities',flush=True)
