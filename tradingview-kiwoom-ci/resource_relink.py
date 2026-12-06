"""Candidate resource relocation. Exact literal matches are not proof of semantic intent."""
import re, collections, zipfile
NUM=r'-?(?:0x[0-9a-fA-F]+|[0-9]+)'
def number(s): return int(s,0)&0xffffffff
def signed(i): return i if i<0x80000000 else i-0x100000000
def load_ids(path,module):
    shift=0x01000000 if module=='kiwoom_s' else 0x02000000
    with zipfile.ZipFile(path) as z:
        ids={}
        for line in z.read('resource-index.tsv').decode().splitlines():
            v,t,n=line.split('\t',2);v=int(v,16)
            if v>>24==((0x7f000000+shift)>>24): ids[v-shift]=(t,n)
    assert len(ids)==(9446 if module=='kiwoom_s' else 5318),len(ids)
    return ids
def rewrite(s,ids,counts,unknown,shift):
    const=re.compile(r'^(\s*const(?:/high16|/16|/4)?\s+[vp]\d+,\s*)('+NUM+r')(\s*(?:#.*)?)$')
    field=re.compile(r'^(\s*\.field\b[^=\n]+:I\s*=\s*)('+NUM+r')(\s*(?:#.*)?)$')
    scalar=re.compile(r'^(\s*)('+NUM+r')(\s*,?\s*(?:#.*)?)$')
    sparse=re.compile(r'^(\s*)('+NUM+r')(\s*->\s*:\S+.*)$')
    packed=re.compile(r'^(\s*\.packed-switch\s+)('+NUM+r')(\s*(?:#.*)?)$')
    ann=re.compile(r'^(\s*[^\s=]+\s*=\s*)('+NUM+r')(\s*,?\s*(?:#.*)?)$')
    def remap(token,kind):
        i=number(token)
        if i in ids:
            counts[kind]+=1
            return hex(signed(i+shift))
        if i>>24==0x7f and (i>>16)&255: unknown[i]+=1
        return token
    out=[]; mode=None; block=[]; width=None; depth=0
    for line in s.splitlines(keepends=True):
        raw=line.rstrip('\n'); end='\n' if line.endswith('\n') else ''; q=raw.strip()
        if mode=='sparse':
            if q=='.end sparse-switch':
                keys=[]; rest=[]
                for row in block:
                    m=sparse.fullmatch(row.rstrip('\n'))
                    if m:
                        v=remap(m[2],'sparse_switch')
                        keys.append((signed(number(v)),m[1]+v+m[3]+'\n'))
                    elif row.strip() and not row.lstrip().startswith('#'): raise ValueError('Unexpected sparse syntax')
                    else:rest.append(row)
                assert len({k for k,_ in keys})==len(keys),'Duplicate sparse keys'
                out.extend(rest);out.extend(x for _,x in sorted(keys));out.append(line);mode=None;block=[]
            else:block.append(line)
            continue
        if mode=='packed':
            if q=='.end packed-switch':
                m=packed.fullmatch(block[0].rstrip('\n'));start=number(m[2]);n=sum(x.lstrip().startswith(':') for x in block[1:]);hits=sum(start+j in ids for j in range(n))
                if hits and hits==n:
                    counts['packed_switch_keys']+=n
                    out.append(m[1]+hex(signed(start+shift))+m[3]+'\n')
                else:
                    if hits:counts['mixed_packed_switch_unmodified']+=1
                    out.append(block[0])
                out.extend(block[1:]);out.append(line);mode=None;block=[]
            else:block.append(line)
            continue
        if q=='.sparse-switch':mode='sparse';out.append(line);continue
        if packed.fullmatch(raw):mode='packed';block=[line];continue
        if q.startswith('.array-data '):
            width=int(q.split()[1],0);out.append(line);continue
        if q=='.end array-data':width=None;out.append(line);continue
        if q.startswith(('.annotation ','.subannotation ')):depth+=1
        if q in ('.end annotation','.end subannotation'):depth=max(0,depth-1)
        for kind,rx in [('const',const),('int_field',field)]+([('int_array',scalar)] if width==4 else [])+([('annotation_int',ann),('annotation_array',scalar)] if depth else []):
            m=rx.fullmatch(raw)
            if m:
                raw=m[1]+remap(m[2],kind)+m[3]
                break
        out.append(raw+end)
    assert mode is None
    return ''.join(out)
