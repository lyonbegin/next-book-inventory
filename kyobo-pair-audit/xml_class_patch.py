"""Private QA: apply only proven eBook-owned XML class relocations.
Preserve resource IDs, original string indexes, all other APK payloads.
"""
import collections,json,pathlib,struct,sys,zipfile
root=pathlib.Path(sys.argv[1]); ev=pathlib.Path(sys.argv[2])
report=json.loads((ev/'xml-dex-crosscheck.json').read_text())
assert not report['xml_parse_failures'] and report['known_crash_detected']
targets=collections.defaultdict(collections.Counter)
for f in report['findings']:
    if f['severity']=='ebook_owned_collision':
        assert f['resource_packages']==['0x80']
        targets[f['path']][f['xml_class']]+=1
assert targets
u16=lambda d,p:struct.unpack_from('<H',d,p)[0]
u32=lambda d,p:struct.unpack_from('<I',d,p)[0]
def put(d,p,v):struct.pack_into('<I',d,p,v)
def chunks(d,start,end):
    while start<end:
        t,h,n=struct.unpack_from('<HHI',d,start)
        assert 8<=h<=n and start+n<=end
        yield start,t,h,n
        start+=n
    assert start==end
def length(d,p,utf8):
    if utf8:
        v=d[p]
        return (((v&127)<<8)|d[p+1],p+2) if v&128 else (v,p+1)
    v=u16(d,p)
    return (((v&32767)<<16)|u16(d,p+2),p+4) if v&32768 else (v,p+2)
def enc_len(n,utf8):
    if utf8:
        assert n<32768
        return bytes([n]) if n<128 else bytes([128|(n>>8),n&255])
    return struct.pack('<H',n) if n<32768 else struct.pack('<HH',32768|(n>>16),n&65535)
def patch(d,wanted):
    assert u16(d,0)==3 and u32(d,4)==len(d)
    h=u16(d,2); items=list(chunks(d,h,len(d)))
    pools=[x for x in items if x[1]==1];assert len(pools)==1
    p,t,pool_header,n=pools[0];pool=d[p:p+n]
    assert pool_header>=28
    count,styles,flags,start,style_start=struct.unpack_from('<5I',pool,8)
    assert styles==0 and style_start==0 and start>=pool_header+4*count
    utf8=bool(flags&256)
    offsets=[u32(pool,pool_header+4*i) for i in range(count)]
    strings=[]
    for off in offsets:
        pos=start+off; size,pos=length(pool,pos,utf8)
        if utf8:
            size,pos=length(pool,pos,True);strings.append(pool[pos:pos+size].decode('utf-8'))
        else:strings.append(pool[pos:pos+2*size].decode('utf-16le'))
    extra=bytearray();newidx={}
    def new(old):
        if old not in newidx:
            v='hitel.kyobopair.ebook.'+old
            raw=v.encode('utf-8' if utf8 else 'utf-16le')
            units=len(v.encode('utf-16le'))//2
            offset=len(pool)-start+len(extra)
            newidx[old]=(count+len(newidx),offset)
            extra.extend(enc_len(units,utf8))
            if utf8:extra.extend(enc_len(len(raw),True))
            extra.extend(raw);extra.extend(b'\0' if utf8 else b'\0\0')
        return newidx[old][0]
    def string(i):return strings[i] if i<len(strings) else None
    seen=collections.Counter(); end_seen=collections.Counter(); body=[]
    for p,t,ph,n in items:
        if t==1:body.append(None);continue
        node=bytearray(d[p:p+n])
        if t in (0x102,0x103):
            tag=string(u32(node,ph+4))
            if tag in wanted:
                put(node,ph+4,new(tag))
                (seen if t==0x102 else end_seen)[tag]+=1
            if t==0x102:
                astart,asz,acount=struct.unpack_from('<HHH',node,ph+8)
                assert asz>=20 and ph+astart+asz*acount<=n
                for i in range(acount):
                    a=ph+astart+i*asz
                    attr=string(u32(node,a+4));raw=u32(node,a+8);kind=node[a+15];val=u32(node,a+16)
                    if attr not in ('class','name','targetClass','layout_behavior') or kind!=3:continue
                    name=string(val)
                    if name not in wanted:continue
                    assert raw==0xffffffff or string(raw)==name
                    idx=new(name)
                    put(node,a+16,idx)
                    if raw!=0xffffffff:put(node,a+8,idx)
                    seen[name]+=1
        body.append(bytes(node))
    assert seen==wanted,(seen,wanted)
    assert all(end_seen[k]<=seen[k] for k in end_seen)
    # Existing indices and encoded strings remain intact; append only new entries.
    header=bytearray(pool[:pool_header]); put(header,8,count+len(newidx));put(header,16,flags&~1);put(header,20,start+4*len(newidx))
    newpool=header+pool[pool_header:pool_header+4*count]+b''.join(struct.pack('<I',off) for _,off in newidx.values())+pool[pool_header+4*count:]+extra
    newpool.extend(b'\0'*((-len(newpool))%4));put(newpool,4,len(newpool))
    out=bytearray(d[:h])+b''.join(newpool if x is None else x for x in body)
    put(out,4,len(out));list(chunks(out,h,len(out)))
    return bytes(out),dict(seen)
def sig(n):
    s=n.upper()
    return s.startswith('META-INF/') and (s.endswith(('.SF','.RSA','.DSA','.EC')) or s=='META-INF/MANIFEST.MF')
src=root/'candidate-theme.apk'; dst=root/'unsigned-xml.apk';changes={}
with zipfile.ZipFile(src) as a,zipfile.ZipFile(dst,'w') as b:
    assert set(targets)<=set(a.namelist())
    for info in a.infolist():
        n=info.filename
        if sig(n):continue
        raw=a.read(n)
        if n in targets:raw,changes[n]=patch(raw,targets[n])
        b.writestr(info,raw)
with zipfile.ZipFile(src) as a,zipfile.ZipFile(dst) as b:
    assert b.testzip() is None
    assert {n for n in b.namelist() if a.read(n)!=b.read(n)}==set(targets)
    assert set(b.namelist())=={n for n in a.namelist() if not sig(n)}
result={'files_changed':len(changes),'class_occurrences_changed':sum(sum(x.values()) for x in changes.values()),'ambiguous_findings_left':sum(f['severity']=='ambiguous_owner' for f in report['findings']),'changed':changes}
(ev/'xml-patch.json').write_text(json.dumps(result,indent=2))
print('XML_PATCH_RESULT',json.dumps({k:v for k,v in result.items() if k!='changed'}),flush=True)
