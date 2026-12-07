"""Add a single hub launcher to the exact private QA APK, preserving all other payloads."""
import collections,hashlib,json,pathlib,struct,sys,zipfile
root=pathlib.Path(sys.argv[1]);ev=pathlib.Path(sys.argv[2]);ev.mkdir(parents=True,exist_ok=True)
src=root/'candidate.apk';out=root/'hub-unsigned.apk'
assert hashlib.sha256(src.read_bytes()).hexdigest()=='a941e0e3572d10719ff7087cf04eae508ccc027da5ad90489577e344c7e02332'
U=0xffffffff
def u16(d,p):return struct.unpack_from('<H',d,p)[0]
def u32(d,p):return struct.unpack_from('<I',d,p)[0]
def put(d,p,v):struct.pack_into('<I',d,p,v)
def pack(*v):return struct.pack('<'+'I'*len(v),*v)
def chunks(d,start,end):
    while start<end:
        t,h,n=struct.unpack_from('<HHI',d,start)
        assert 8<=h<=n and start+n<=end
        yield t,bytes(d[start:start+n]);start+=n
    assert start==end
def length(d,p,u8):
    if u8:
        v=d[p];return (((v&127)<<8)|d[p+1],p+2) if v&128 else (v,p+1)
    v=u16(d,p);return (((v&32767)<<16)|u16(d,p+2),p+4) if v&32768 else (v,p+2)
def enc(n,u8):
    if u8:
        assert n<32768
        return bytes([n]) if n<128 else bytes([128|(n>>8),n&255])
    return struct.pack('<H',n) if n<32768 else struct.pack('<HH',32768|(n>>16),n&65535)
def patch(d):
    h=u16(d,2);assert u16(d,0)==3 and u32(d,4)==len(d)
    items=list(chunks(d,h,len(d)));pools=[x for t,x in items if t==1];assert len(pools)==1
    pool=pools[0];ph=u16(pool,2)
    count,styles,flags,start,style_start=struct.unpack_from('<5I',pool,8)
    assert styles==style_start==0 and start>=ph+4*count
    utf8=bool(flags&256);strings=[];offsets=[]
    for i in range(count):
        off=u32(pool,ph+4*i);offsets.append(off);p=start+off;n,p=length(pool,p,utf8)
        if utf8:n,p=length(pool,p,True)
        strings.append(pool[p:p+(n if utf8 else 2*n)].decode('utf-8' if utf8 else 'utf-16le'))
    original_strings=list(strings);extra=bytearray()
    def idx(s):
        if s in strings:return strings.index(s)
        i=len(strings);strings.append(s);offsets.append(len(pool)-start+len(extra))
        raw=s.encode('utf-8' if utf8 else 'utf-16le')
        extra.extend(enc(len(s.encode('utf-16le'))//2,utf8))
        if utf8:extra.extend(enc(len(raw),True))
        extra.extend(raw);extra.extend(b'\0' if utf8 else b'\0\0')
        return i
    def st(i):return None if i==U else strings[i]
    maps=[x for t,x in items if t==0x180];assert len(maps)==1
    resource_map=maps[0];rh=u16(resource_map,2)
    ids=[u32(resource_map,i) for i in range(rh,len(resource_map),4)]
    # Use already existing Android attribute resource IDs, never guess IDs.
    ns=idx('http://schemas.android.com/apk/res/android')
    def attrindex(s):
        hits=[i for i,x in enumerate(original_strings) if x==s and i<len(ids) and ids[i]>>24==1]
        assert len(hits)==1,(s,hits);return hits[0]
    def tag(x):return st(u32(x,u16(x,2)+4))
    def attrs(x):
        a=u16(x,2);ast,asz,num=struct.unpack_from('<HHH',x,a+8)
        return {st(u32(x,a+ast+i*asz+4)):st(u32(x,a+ast+i*asz+16)) if x[a+ast+i*asz+15]==3 else u32(x,a+ast+i*asz+16) for i in range(num)}
    def begin(name,at):
        aa=[]
        for k,v in at.items():
            i=attrindex(k)
            if isinstance(v,bool):a=pack(ns,i,U)+struct.pack('<HBBI',8,0,0x12,0xffffffff if v else 0)
            else:
                vi=idx(v);a=pack(ns,i,vi)+struct.pack('<HBBI',8,0,3,vi)
            aa.append((ids[i],a))
        aa.sort()
        ext=pack(U,idx(name))+struct.pack('<6H',20,20,len(aa),0,0,0)
        return struct.pack('<HHI',0x102,16,36+20*len(aa))+pack(0,U)+ext+b''.join(a for _,a in aa)
    def end(name):return struct.pack('<HHI',0x103,16,24)+pack(0,U,U,idx(name))
    def element(n,a,children=b''):return begin(n,a)+children+end(n)
    # Identify exact filter boundaries and owners in original manifest.
    stack=[];filters=[];apps=0;application=None;components=[]
    for j,(t,x) in enumerate(items):
        if t==0x102:
            name=tag(x);at=attrs(x);owner=next((e['attrs'].get('name') for e in reversed(stack) if e['tag'] in ('activity','activity-alias')),None)
            rec={'tag':name,'attrs':at,'start':j,'children':[],'owner':owner}
            if stack:stack[-1]['children'].append(rec)
            stack.append(rec)
            if name=='application':apps+=1;application=rec
            if name in ('activity','activity-alias','provider','service','receiver'):components.append({'tag':name,'name':at.get('name'),'process':at.get('process')})
        elif t==0x103:
            rec=stack.pop();assert rec['tag']==tag(x)
            rec['end']=j
            if rec['tag']=='intent-filter':filters.append(rec)
    assert not stack and apps==1 and application
    assert application['attrs'].get('appComponentFactory')=='kr.hitel.kyobopair.qa.PairFactory',application['attrs']
    assert any(c['name']=='mok.android.ui.activity.intro.IntroActivity' and c['tag']=='activity' and c['process'] in (None,'kr.hitel.kyobopair.qa') for c in components)
    assert any(c['name']=='com.kyobo.ebook.common.b2c.ui.introV2.IntroV2DefaultAlias' and c['tag']=='activity-alias' for c in components)
    drop=set();owners=[]
    for f in filters:
        acts=[c['attrs'].get('name') for c in f['children'] if c['tag']=='action']
        cats=[c for c in f['children'] if c['tag']=='category' and c['attrs'].get('name')=='android.intent.category.LAUNCHER']
        if 'android.intent.action.MAIN' not in acts or not cats:continue
        assert f['owner'];owners.append(f['owner'])
        # Remove only launcher category; preserve non-launcher/deep-link filters.
        if len(f['children'])==len(cats)+1 and acts==['android.intent.action.MAIN']:
            drop.update(range(f['start'],f['end']+1))
        else:
            for c in cats:drop.update(range(c['start'],c['end']+1))
    assert len(owners)>=2,owners
    cls='kr.hitel.kyobopair.qa.HubActivity'
    assert not any(str(c['name']).startswith(cls) for c in components)
    additions=element('activity',{'name':cls,'process':':hub','exported':True},element('intent-filter',{},element('action',{'name':'android.intent.action.MAIN'})+element('category',{'name':'android.intent.category.LAUNCHER'})+element('category',{'name':'android.intent.category.DEFAULT'})))
    additions+=element('service',{'name':cls+'$StoreReady','exported':False})
    additions+=element('service',{'name':cls+'$EbookReady','process':':ebook','exported':False})
    nh=bytearray(pool[:ph]);n=len(strings)-count
    put(nh,8,len(strings));put(nh,16,flags&~1);put(nh,20,start+4*n)
    np=nh+b''.join(pack(o) for o in offsets)+pool[ph+4*count:]+extra
    np.extend(b'\0'*((-len(np))%4));put(np,4,len(np))
    result=bytearray(d[:h])
    for j,(t,x) in enumerate(items):
        if j in drop:continue
        if j==application['end']:result.extend(additions)
        result.extend(np if t==1 else x)
    put(result,4,len(result));list(chunks(result,h,len(result)))
    return bytes(result),{'former_launchers':owners,'removed_chunks':len(drop),'new_launcher':cls,'launcher_categories':['android.intent.category.LAUNCHER','android.intent.category.DEFAULT'],'module_processes_retained':True,'original_components':len(components),'added_components':3}
def sig(n):
    s=n.upper();return s.startswith('META-INF/') and (s.endswith(('.SF','.RSA','.DSA','.EC')) or s=='META-INF/MANIFEST.MF')
with zipfile.ZipFile(src) as a,zipfile.ZipFile(out,'w') as b:
    m,report=patch(a.read('AndroidManifest.xml'))
    for info in a.infolist():
        if sig(info.filename):continue
        if info.filename=='AndroidManifest.xml':b.writestr(info,m)
        elif info.filename=='classes9.dex':b.writestr(info,(root/'hub-dex/classes.dex').read_bytes())
        else:b.writestr(info,a.read(info))
with zipfile.ZipFile(src) as a,zipfile.ZipFile(out) as b:
    assert b.testzip() is None
    assert set(b.namelist())=={n for n in a.namelist() if not sig(n)}
    assert {n for n in b.namelist() if a.read(n)!=b.read(n)}=={'AndroidManifest.xml','classes9.dex'}
report['changed_payloads']=['AndroidManifest.xml','classes9.dex'];report['other_payloads_identical']=True
(ev/'hub-patch.json').write_text(json.dumps(report,indent=2));print('HUB_PATCH',json.dumps(report),flush=True)
