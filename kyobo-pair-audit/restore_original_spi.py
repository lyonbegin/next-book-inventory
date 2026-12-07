"""Restore original SPI declarations for private offline compatibility QA.
Only original service records, class mappings and public constructors are used.
Shared platform/security provider declarations are deferred for isolation review.
"""
import collections,hashlib,json,pathlib,re,struct,sys,zipfile
root=pathlib.Path(sys.argv[1]); ev=pathlib.Path(sys.argv[2]);ev.mkdir(parents=True,exist_ok=True)
src=root/'candidate-xml.apk'; out=root/'unsigned-spi.apk'
expected='b78bc694377347d683c28a71a8718054a57f057eb96f872ded029d3d2082001b'
assert hashlib.sha256(src.read_bytes()).hexdigest()==expected
# Extracted from the two hash-verified original APK ZIP service records.
originals={
 'store':{'sha256':'35f9f23ab992a50ddcad16ddc33c14ad3fb90b03ef30250ac44c21472e27c5be','services':{
 'dk.v':['ek.b'],'ek.a':['ek.a'],'wh.a1':['xh.q0'],'wh.l0':['xh.y2','ei.s','ei.m'],'wh.o0':['yh.h'],'x8.a':['x8.a']}},
 'ebook':{'sha256':'fee563b2157a0e522f6c5f060b5359194901c1acc3544ee82d64d0b1362ec734','services':{
 'com.fasterxml.jackson.core.JsonFactory':['com.fasterxml.jackson.core.JsonFactory'],
 'io.jsonwebtoken.CompressionCodec':['io.jsonwebtoken.impl.compression.DeflateCompressionCodec','io.jsonwebtoken.impl.compression.GzipCompressionCodec'],
 'io.jsonwebtoken.io.Deserializer':['io.jsonwebtoken.orgjson.io.OrgJsonDeserializer'],
 'io.jsonwebtoken.io.Serializer':['io.jsonwebtoken.orgjson.io.OrgJsonSerializer'],
 'java.security.Provider':['org.bouncycastle.jce.provider.BouncyCastleProvider','org.bouncycastle.pqc.jcajce.provider.BouncyCastlePQCProvider'],
 'kotlinx.coroutines.I':['U5.b'],'kotlinx.coroutines.internal.q':['U5.a']}}}
prefix='hitel.kyobopair.ebook.'
def u32(d,p):return struct.unpack_from('<I',d,p)[0]
def u16(d,p):return struct.unpack_from('<H',d,p)[0]
def leb(d,p):
    n=shift=0
    while True:
        b=d[p];p+=1;n|=(b&127)<<shift
        if not b&128:return n,p
        shift+=7
def name(x):return x[1:-1].replace('/','.') if x.startswith('L') and x.endswith(';') else x
defs={}
with zipfile.ZipFile(src) as z:
    assert not any(n.startswith('META-INF/services/') and not n.endswith('/') for n in z.namelist())
    for fn in z.namelist():
        if not re.fullmatch(r'classes\d*\.dex',fn):continue
        d=z.read(fn);sn,so,tn,to,pn,po,fnn,fo,mn,mo,cn,co=struct.unpack_from('<12I',d,56)
        strings=[]
        for i in range(sn):
            _,p=leb(d,u32(d,so+4*i));strings.append(d[p:d.index(b'\0',p)].replace(b'\xc0\x80',b'\0').decode('utf-8','surrogatepass'))
        types=[name(strings[u32(d,to+4*i)]) for i in range(tn)]
        for i in range(cn):
            c,flags,sup,interfaces,_,_,data,_=struct.unpack_from('<8I',d,co+32*i)
            parents=[] if sup==0xffffffff else [types[sup]]
            if interfaces:parents.extend(types[u16(d,interfaces+4+2*j)] for j in range(u32(d,interfaces)))
            public_noarg=False
            if data:
                counts=[]
                for _ in range(4):v,data=leb(d,data);counts.append(v)
                for j,count in enumerate(counts):
                    idx=0
                    for _ in range(count):
                        delta,data=leb(d,data);idx+=delta;access,data=leb(d,data)
                        if j<2:continue
                        _,data=leb(d,data)
                        owner,proto,sid=struct.unpack_from('<HHI',d,mo+8*idx)
                        params=u32(d,po+12*proto+8)
                        if owner==c and strings[sid]=='<init>' and (params==0 or u32(d,params)==0) and access&1:public_noarg=True
            assert types[c] not in defs
            defs[types[c]]={'parents':parents,'flags':flags,'public_noarg':public_noarg,'dex':fn}
assert len(defs)==55120
def subtype(a,b):
    seen=set();todo=[a]
    while todo:
        x=todo.pop()
        if x==b:return True
        if x in seen:continue
        seen.add(x);todo.extend(defs.get(x,{}).get('parents',[]))
    return False
def mapped(owner,n):
    # The original class-table comparison found every listed local service
    # interface/provider uniquely owned by the originating APK.
    if owner=='ebook' and prefix+n in defs:return prefix+n
    assert n in defs, n
    return n
records={}; blocked=[]
for owner,v in originals.items():
    for interface,providers in v['services'].items():
        if interface=='java.security.Provider':
            blocked.append({'owner':owner,'interface':interface,'reason':'shared platform service discovery requires separate isolation review; no security provider changes'})
            continue
        try:
            i=mapped(owner,interface);ps=[mapped(owner,p) for p in providers]
            assert all(subtype(p,i) and defs[p]['flags']&1 and not defs[p]['flags']&0x600 and defs[p]['public_noarg'] for p in ps), 'provider type/public no-arg constructor condition failed'
            path='META-INF/services/'+i
            assert path not in records,'shared service path'
            records[path]={'owner':owner,'original_interface':interface,'original_providers':providers,'mapped_interface':i,'mapped_providers':ps,'provider_evidence':{p:defs[p] for p in ps}}
        except AssertionError as e:
            blocked.append({'owner':owner,'interface':interface,'reason':str(e)})
for key,provider in [('kotlinx.coroutines.internal.q','U5.a'),('kotlinx.coroutines.I','U5.b')]:
    assert records['META-INF/services/'+prefix+key]['mapped_providers']==[provider]
def sig(n):
    s=n.upper();return s.startswith('META-INF/') and (s.endswith(('.SF','.RSA','.DSA','.EC')) or s=='META-INF/MANIFEST.MF')
with zipfile.ZipFile(src) as a,zipfile.ZipFile(out,'w') as b:
    for info in a.infolist():
        if not sig(info.filename):b.writestr(info,a.read(info))
    for path,record in records.items():
        b.writestr(path,('\n'.join(record['mapped_providers'])+'\n').encode(),compress_type=zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(src) as a,zipfile.ZipFile(out) as b:
    assert b.testzip() is None
    assert set(b.namelist())=={n for n in a.namelist() if not sig(n)}|set(records)
    assert all(a.read(n)==b.read(n) for n in a.namelist() if not sig(n))
    for path,record in records.items():assert b.read(path).decode().splitlines()==record['mapped_providers']
report={'originals':originals,'restored_count':len(records),'restored':records,'blocked':blocked,'all_existing_payloads_unchanged':True,'runtime_verified':False}
(ev/'spi-repair.json').write_text(json.dumps(report,indent=2))
print('SPI_REPAIR_RESULT',json.dumps(report),flush=True)
