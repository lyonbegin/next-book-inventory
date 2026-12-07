"""Inspect the actual failing resource bag and layout in the private QA candidate."""
import hashlib,json,pathlib,struct,subprocess,sys,zipfile
apk=pathlib.Path(sys.argv[1]); aapt=sys.argv[2]
assert hashlib.sha256(apk.read_bytes()).hexdigest()=='4b55c61ddd37a6d7073e09ce36687838a66620497050eb5828b6bd5a735cc6f7'
u16=lambda d,p:struct.unpack_from('<H',d,p)[0]
u32=lambda d,p:struct.unpack_from('<I',d,p)[0]
def chunks(d,start,end):
    p=start
    while p<end:
        t,h,n=struct.unpack_from('<HHI',d,p)
        assert 8<=h<=n and p+n<=end,(hex(t),p,h,n,end)
        yield p,t,h,n
        p+=n
    assert p==end
targets={0x80140014,0x8014000d,0x80140264,0x80140017,0x80140019,0x80040316,0x7f1201ba}
def hx(x):return f'0x{x:08x}'
report={'packages':[],'entries':[],'layouts':[]}
with zipfile.ZipFile(apk) as z:
    d=z.read('resources.arsc')
    for p,t,h,n in chunks(d,u16(d,2),u32(d,4)):
        if t!=0x0200:continue
        pid=u32(d,p+8); name=d[p+12:p+268].decode('utf-16le').split('\0')[0]
        offset=u32(d,p+284) if h>=288 else 0
        pkg={'id':hx(pid),'name':name,'type_id_offset':offset,'library_chunks':[]}
        report['packages'].append(pkg)
        for q,ct,ch,cn in chunks(d,p+h,p+n):
            if ct==0x0203:
                num=u32(d,q+8)
                pkg['library_chunks'].append([{'id':hx(u32(d,q+ch+i*260)),'name':d[q+ch+i*260+4:q+ch+(i+1)*260].decode('utf-16le').split('\0')[0]} for i in range(num)])
            if ct!=0x0201:continue
            tid=d[q+8]+offset; flags=d[q+9]
            count=u32(d,q+12); es=u32(d,q+16)
            for rid in targets:
                if rid>>24!=pid or (rid>>16)&255!=tid:continue
                index=rid&65535
                if flags&1:
                    found=[u16(d,q+ch+4*i+2)*4 for i in range(count) if u16(d,q+ch+4*i)==index]
                    if not found:continue
                    off=found[0]
                elif flags&2:
                    if index>=count:continue
                    off=u16(d,q+ch+2*index)
                    if off==65535:continue
                    off*=4
                else:
                    if index>=count:continue
                    off=u32(d,q+ch+4*index)
                    if off==0xffffffff:continue
                e=q+es+off; size=u16(d,e); ef=u16(d,e+2)
                entry={'id':hx(rid),'entry_flags':ef,'config_hex':d[q+20:q+ch].hex(),'type_flags':flags}
                if ef&1:
                    parent=u32(d,e+8); maps=u32(d,e+12)
                    keys=[]; selected=[]
                    for i in range(maps):
                        m=e+size+12*i
                        key=u32(d,m); typ=d[m+7]; value=u32(d,m+8)
                        keys.append(key)
                        if key==0x80040316 or key>>24 in (0x7f,0x80):selected.append({'key':hx(key),'type':typ,'value':hx(value)})
                    entry.update(parent=hx(parent),map_count=maps,keys_sorted_unsigned=keys==sorted(keys),keys_unique=len(keys)==len(set(keys)),local_maps=selected)
                report['entries'].append(entry)
    for n in z.namelist():
        if n.startswith('res/layout') and n.endswith('/activity_intro.xml'):
            p=subprocess.run([aapt,'dump','xmltree','--file',n,str(apk)],capture_output=True,text=True,check=True)
            report['layouts'].append({'path':n,'xml':p.stdout[:24000]})
assert any(e['id']=='0x80140014' for e in report['entries'])
print('THEME_RESOURCE_BAG_EVIDENCE',json.dumps(report,ensure_ascii=False),flush=True)
