"""Remap only the store's existing app-owned IDs, preserving resource names and payloads."""
import argparse, collections, hashlib, json, re, struct, zipfile
from pathlib import Path
U16=lambda b,p:struct.unpack_from('<H',b,p)[0]
U32=lambda b,p:struct.unpack_from('<I',b,p)[0]
def W(b,p,v):struct.pack_into('<I',b,p,v)
def chunks(b,start,end):
    while start<end:
        t,h,n=struct.unpack_from('<HHI',b,start)
        assert 8<=h<=n and start+n<=end,(hex(t),start,h,n,end)
        yield start,t,h,n
        start+=n
    assert start==end
DELTA=0x4000
REF={1,2,7,8}
def inventory(b):
    result=set()
    for p,t,h,n in chunks(b,U16(b,2),len(b)):
        if t!=0x200: continue
        pkg=U32(b,p+8)
        for q,qt,qh,qn in chunks(b,p+h,p+n):
            if qt!=0x201:continue
            assert b[q+9]==0, 'Unexpected sparse/offset16 encoding'
            typ=b[q+8]
            for j in range(U32(b,q+12)):
                if U32(b,q+qh+4*j)!=0xffffffff:result.add(pkg<<24|typ<<16|j)
    return result
def ref(b,p,m,counts,kind):
    v=U32(b,p)
    if v in m: W(b,p,m[v]);counts[kind]+=1
def val(b,p,m,c,kind):
    assert U16(b,p)>=8
    if b[p+3] in REF:ref(b,p+4,m,c,kind)
def table(b,m,c):
    out=bytearray(b[:U16(b,2)])
    for p,t,h,n in chunks(b,U16(b,2),len(b)):
        if t!=0x200:
            assert t==1
            out+=b[p:p+n];continue
        assert U32(b,p+8)==0x7f and (h<288 or U32(b,p+284)==0)
        pkg=bytearray(b[p:p+h]); oldstr={U32(pkg,268):268,U32(pkg,276):276}
        for q,qt,qh,qn in chunks(b,p+h,p+n):
            x=bytearray(b[q:q+qn])
            if q-p in oldstr:W(pkg,oldstr[q-p],len(pkg))
            if qt==0x202:
                size=U32(x,12); assert qh+size*4==len(x)
                W(x,12,size+DELTA)
                x=x[:qh]+bytearray(DELTA*4)+x[qh:]
            elif qt==0x201:
                assert x[9]==0
                size=U32(x,12); start=U32(x,16)
                assert qh+size*4==start
                for j in range(size):
                    o=U32(x,qh+4*j)
                    if o==0xffffffff:continue
                    e=start+o; es=U16(x,e); flags=U16(x,e+2)
                    if flags&8:
                        if flags>>8 in REF: ref(x,e+4,m,c,'arsc_compact')
                    elif flags&1:
                        ref(x,e+8,m,c,'arsc_bag_parent')
                        for k in range(U32(x,e+12)):
                            a=e+es+12*k
                            ref(x,a,m,c,'arsc_bag_key')
                            val(x,a+4,m,c,'arsc_bag_value')
                    else:val(x,e+es,m,c,'arsc_value')
                W(x,12,size+DELTA);W(x,16,start+DELTA*4)
                x=x[:qh]+b'\xff'*(DELTA*4)+x[qh:]
            else:assert qt==1,hex(qt)
            W(x,4,len(x));pkg+=x
        W(pkg,4,len(pkg));out+=pkg
    W(out,4,len(out));return bytes(out)
def xml(b,m,c):
    x=bytearray(b)
    for p,t,h,n in chunks(x,U16(x,2),len(x)):
        if t==0x180:
            for a in range(p+h,p+n,4):ref(x,a,m,c,'xml_resource_map')
        elif t==0x102:
            ext=p+h; start=U16(x,ext+8); size=U16(x,ext+10); count=U16(x,ext+12)
            assert size>=20
            for j in range(count):val(x,ext+start+j*size+12,m,c,'xml_attribute')
        elif t==0x104:
            if U16(x,p+h+4):val(x,p+h+4,m,c,'xml_cdata')
        else:assert t in {1,0x100,0x101,0x103},hex(t)
    return bytes(x)
def prepare(store,ebook,out,report,mapping):
    c=collections.Counter(); native={}; asset_hits={}
    with zipfile.ZipFile(store) as z,zipfile.ZipFile(ebook) as ez:
        old=inventory(z.read('resources.arsc')); other=inventory(ez.read('resources.arsc'))
        m={i:i+DELTA for i in sorted(old)}
        assert all((i&0xffff)<DELTA for i in old|other)
        assert not set(m.values())&other and not set(m.values())&old
        with zipfile.ZipFile(out,'w') as w:
            for info in z.infolist():
                name=info.filename; b=z.read(name)
                if name.startswith('META-INF/') and name.upper().endswith(('.RSA','.DSA','.EC','.SF','MANIFEST.MF')):continue
                if name=='resources.arsc':
                    b=table(b,m,c);assert inventory(b)==set(m.values())
                elif b[:2]==b'\x03\x00' and len(b)>=8 and U32(b,4)==len(b):
                    b=xml(b,m,c);c['binary_xml_files']+=1
                elif name.endswith('.so'):
                    hits=sum(1 for p in range(0,len(b)-3,4) if U32(b,p) in m)
                    if hits:native[name]=hits
                elif name.startswith('assets/'):
                    hits=sum(1 for s in re.findall(rb'(?<![\w])[0-9a-fA-Fx]{8,10}(?![\w])',b) if s.startswith(b'0x') and int(s,16) in m)
                    if hits:asset_hits[name]=hits
                w.writestr(info,b)
    Path(mapping).write_text(json.dumps({hex(k):hex(v) for k,v in m.items()},indent=2))
    data=dict(store_ids=len(old),ebook_ids=len(other),before_overlap=len(old&other),after_overlap=len(set(m.values())&other),changed_ids=len(m),old_ids_remaining=len(set(m.values())&old),delta=hex(DELTA),counts=c,native_aligned_candidates=native,asset_hex_candidates=asset_hits,ebook_sha256=hashlib.sha256(Path(ebook).read_bytes()).hexdigest())
    Path(report).write_text(json.dumps(data,indent=2));print(json.dumps(data,indent=2))
    assert not native and not asset_hits, 'Unclassified reference candidates require review'
def smali(root,mapping,report,check=False):
    m={int(k,16):int(v,16) for k,v in json.loads(Path(mapping).read_text()).items()}
    # Baksmali emits hex integer literals. Limit replacement to unquoted tokens,
    # preserving strings, descriptor names, comments and unrelated numeric values.
    token=re.compile(r'(?<![\w$./:;>])(?:0x[0-9a-fA-F]{1,8}|\d{10})(?![\w$./:;<])')
    quoted=re.compile(r'("(?:\\.|[^"\\])*"|#.*$)')
    c=collections.Counter()
    for f in Path(root).rglob('*.smali'):
        lines=f.read_text().splitlines(keepends=True); result=[]; changed=False
        for line in lines:
            if not line.lstrip().startswith(('.', 'const', '0x', '1', '2', '-')):result.append(line);continue
            parts=quoted.split(line)
            def repl(match):
                v=int(match.group(),0)
                if v not in m:return match.group()
                c['tokens']+=1
                return hex(m[v])
            for i in range(0,len(parts),2):parts[i]=token.sub(repl,parts[i])
            s=''.join(parts)
            if s!=line:
                if re.match(r'\s*const/high16\s',s):s=s.replace('const/high16','const',1)
                changed=True
                c['lines']+=1
            result.append(s)
        if changed:
            if not check:f.write_text(''.join(result))
            c['files']+=1
    Path(report).write_text(json.dumps(c,indent=2));print(c)
    if check:assert not c['tokens'], 'Old resource ID literals remain'
def repack(inp,dex,out):
    with zipfile.ZipFile(inp) as z,zipfile.ZipFile(out,'w') as w:
        for info in z.infolist():
            b=(Path(dex)/info.filename).read_bytes() if re.fullmatch(r'classes\d*\.dex',info.filename) else z.read(info.filename)
            w.writestr(info,b)
if __name__=='__main__':
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='cmd',required=True)
    for name,args in [('prepare',['store','ebook','out','report','mapping']),('smali',['root','mapping','report']),('check',['root','mapping','report']),('repack',['inp','dex','out'])]:
        s=sub.add_parser(name)
        for a in args:s.add_argument(a)
    a=vars(p.parse_args());cmd=a.pop('cmd');smali(**a,check=True) if cmd=='check' else globals()[cmd](**a)
