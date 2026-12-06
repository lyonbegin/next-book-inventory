#!/usr/bin/env python3
"""Read-only audit of the signed APK, without executing application code."""
import collections as C, hashlib, json, pathlib, re, struct, subprocess, sys, zipfile
apk=pathlib.Path(sys.argv[1]); aapt=sys.argv[2]; out=pathlib.Path(sys.argv[3]); out.mkdir(parents=True,exist_ok=True)
def u16(d,p): return struct.unpack_from('<H',d,p)[0]
def u32(d,p): return struct.unpack_from('<I',d,p)[0]
def leb(d,p):
    v=s=0
    while True:
        x=d[p];p+=1;v|=(x&127)<<s
        if x<128:return v,p
        s+=7
def dex(d):
    assert d[:4]==b'dex\n'
    sn,so,tn,to,pn,po,fn,fo,mn,mo,cn,co=struct.unpack_from('<12I',d,56)
    strings=[]
    for i in range(sn):
        _,p=leb(d,u32(d,so+4*i))
        strings.append(d[p:d.index(b'\0',p)].replace(b'\xc0\x80',b'\0').decode('utf-8','surrogatepass'))
    types=[strings[u32(d,to+4*i)] for i in range(tn)]
    def tl(p):
        return tuple(types[u16(d,p+4+2*i)] for i in range(u32(d,p))) if p else ()
    protos=[(types[u32(d,po+12*i+4)],tl(u32(d,po+12*i+8))) for i in range(pn)]
    fields=[(types[c],strings[n],types[t]) for c,t,n in (struct.unpack_from('<HHI',d,fo+8*i) for i in range(fn))]
    methods=[(types[c],strings[n],protos[t]) for c,t,n in (struct.unpack_from('<HHI',d,mo+8*i) for i in range(mn))]
    defs={}
    for i in range(cn):
        c,_,sup,it,_,_,data,_=struct.unpack_from('<8I',d,co+32*i)
        f=set();m=set()
        if data:
            counts=[]
            for _ in range(4):
                n,data=leb(d,data);counts.append(n)
            for j,count in enumerate(counts):
                idx=0
                for _ in range(count):
                    delta,data=leb(d,data);idx+=delta
                    _,data=leb(d,data)
                    if j<2:f.add(fields[idx][1:])
                    else:
                        _,data=leb(d,data);m.add(methods[idx][1:])
        defs[types[c]]={'parents':((types[sup],) if sup!=0xffffffff else ())+tl(it),'fields':f,'methods':m}
    return types,fields,methods,defs
def xml_refs(d):
    if len(d)<8 or u16(d,0)!=3:return
    end=u32(d,4);p=u16(d,2)
    while p+8<=end<=len(d):
        typ,hs,size=struct.unpack_from('<HHI',d,p)
        if size<hs or hs<8 or p+size>end:raise ValueError('invalid XML chunk')
        if typ==0x180:
            for q in range(p+hs,p+size,4):
                yield 'attribute_name',u32(d,q)
        if typ==0x102:
            base=p+hs
            start,asz,count=struct.unpack_from('<HHH',d,base+8)
            if asz<20 or base+start+asz*count>p+size:raise ValueError('invalid XML attributes')
            for i in range(count):
                q=base+start+i*asz
                kind=d[q+15]; val=u32(d,q+16)
                if kind in (1,2,7,8):yield 'typed_value_'+str(kind),val
        p+=size
report={'apk_sha256':hashlib.sha256(apk.read_bytes()).hexdigest(),'dex':[],'limitations':['DEX type and member tables are static references, not proof of executed code paths.','External parents, reflection, JNI and dynamic resource lookups require separate verification.','Original APK byte-for-byte comparison is not performed unless original input evidence is available.']}
defs={}; alltypes=set(); refs={'fields':set(),'methods':set()}; dup=[]; missing_xml=C.Counter(); xml_samples={}; xml_errors=[]
dump=subprocess.run([aapt,'dump','resources',str(apk)],check=True,capture_output=True,text=True).stdout
(out/'resources.txt').write_text(dump)
ids={int(x,16) for x in re.findall(r'(?im)^\s*resource\s+(0x[0-9a-f]{8})\b',dump)}
assert ids,'aapt2 did not expose resource definitions'
with zipfile.ZipFile(apk) as z:
    assert z.testzip() is None
    assert len(z.namelist())==len(set(z.namelist()))
    for name in sorted(n for n in z.namelist() if re.fullmatch(r'classes\d*\.dex',n)):
        raw=z.read(name); types,fields,methods,classes=dex(raw)
        dup.extend(defs.keys()&classes.keys());defs.update(classes);alltypes.update(types)
        refs['fields'].update(fields);refs['methods'].update(methods)
        report['dex'].append({'name':name,'classes':len(classes),'sha256':hashlib.sha256(raw).hexdigest(),'type_refs':len(types),'field_refs':len(fields),'method_refs':len(methods)})
    scanned=0; refcounts=C.Counter(); target_xml=[]
    for name in z.namelist():
        if not(name=='AndroidManifest.xml' or name.startswith('res/') and name.endswith('.xml')):continue
        try:
            data=z.read(name)
            if len(data)<8 or u16(data,0)!=3:continue
            scanned+=1
            for kind,val in xml_refs(data):
                if val>>24 not in (0x7f,0x80):continue
                refcounts[kind]+=1
                if val==0x80040316:target_xml.append((name,kind))
                if val not in ids:
                    k=(kind,hex(val));missing_xml[k]+=1
                    if len(xml_samples.setdefault(str(k),[]))<5:xml_samples[str(k)].append(name)
        except Exception as e:xml_errors.append((name,str(e)))
    report['xml']={'binary_xml_files':scanned,'local_ref_counts':dict(refcounts),'missing_local_refs':sum(missing_xml.values()),'missing_distinct':len(missing_xml),'missing_samples':xml_samples,'parse_errors':xml_errors,'target_attr_xml':target_xml[:40]}
report['classes']={'unique':len(defs),'duplicates':dup,'relocated_ebook':sum(k.startswith('Lhitel/kyobopair/ebook/') for k in defs)}
def base(t):return t.lstrip('[')
external=sorted({base(t) for t in alltypes if base(t).startswith('L') and base(t) not in defs})
report['types']={'external_count':len(external),'external_samples':external[:80],'missing_relocated':[t for t in external if t.startswith('Lhitel/kyobopair/ebook/')]}
def resolve(owner,kind,key):
    seen=set();todo=[owner];unknown=False
    while todo:
        c=todo.pop()
        if c in seen:continue
        seen.add(c)
        if c not in defs:unknown=True;continue
        d=defs[c]
        if key in d[kind]:return 'found'
        if kind=='methods' and key[0]=='<init>':continue
        todo.extend(d['parents'])
    return 'external_ancestor' if unknown else 'not_found'
for kind,items in refs.items():
    counts=C.Counter();samples=C.defaultdict(list)
    for r in sorted(items):
        if r[0] not in defs:continue
        status=resolve(r[0],kind,r[1:]);counts[status]+=1
        if status!='found' and len(samples[status])<30:samples[status].append(r)
    report[kind]={'local_owner_refs':sum(counts.values()),'counts':dict(counts),'samples':dict(samples)}
lines=dump.splitlines();target=[i for i,l in enumerate(lines) if re.search(r'(?i)\b0x80040316\b',l)]
themes=[i for i,l in enumerate(lines) if re.search(r'(?i)^\s*resource\s+0x[0-9a-f]+\s+.*style/(AppTheme_DEFAULT|AppTheme|Theme\.AppCompat\.Empty)\b',l)]
report['resources']={'ids':len(ids),'store_ids':sum(i>>24==0x7f for i in ids),'ebook_ids':sum(i>>24==0x80 for i in ids),'target_attr_defined':0x80040316 in ids,'target_attr_context':[lines[i].strip() for i in target[:30]],'theme_headers':[lines[i].strip() for i in themes]}
report['checks']={'nine_dex':len(report['dex'])==9,'expected_classes':len(defs)==55120,'no_duplicate_classes':not dup,'no_missing_relocated_types':not report['types']['missing_relocated'],'xml_local_refs_resolve':not missing_xml and not xml_errors,'target_attr_defined':0x80040316 in ids}
(out/'static-audit.json').write_text(json.dumps(report,indent=2,ensure_ascii=True))
print(json.dumps(report,indent=2,ensure_ascii=True))
print('STATIC_AUDIT_COMPLETE; findings are not a runtime pass')
