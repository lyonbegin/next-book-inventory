"""Candidate multidex link. No resource/manifest or native runtime compatibility claim."""
import pathlib, sys, re, zipfile, subprocess, struct, hashlib, json, collections, shutil
import resource_relink
resource_counts=collections.Counter(); unknown_resources=collections.Counter()
root=pathlib.Path(sys.argv[1]); evidence=pathlib.Path(sys.argv[2]); evidence.mkdir(exist_ok=True,parents=True)
tools=root/'tools'; work=root/'link'; work.mkdir(exist_ok=True)
def tool(jar,*args):
    subprocess.run(['java','-Xmx2500m','-jar',str(tools/jar),*map(str,args)],check=True)
def descriptor(path):
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith('.class '):
            d=line.rsplit(' ',1)[-1]
            if not d.startswith('L') or not d.endswith(';'): raise ValueError('unsupported class descriptor')
            return d
    raise ValueError('missing .class declaration')
def dex_defs(data):
    def u32(off): return struct.unpack_from('<I',data,off)[0]
    def skip_uleb(pos):
        while data[pos]&128: pos+=1
        return pos+1
    assert data[:4]==b'dex\n'
    sn,so,tn,to,pn,po,fn,fo,mn,mo,cn,co=struct.unpack_from('<12I',data,56)
    def string(i):
        p=skip_uleb(u32(so+i*4))
        return data[p:data.index(b'\0',p)].replace(b'\xc0\x80',b'\0').decode('utf-8','surrogatepass')
    return {string(u32(to+u32(co+i*32)*4)) for i in range(cn)}
modules=('tradingview','kiwoom_s','kiwoom_global')
resource_ids={m:resource_relink.load_ids(root/(m+'-resource-index.zip'),m) for m in modules[1:]}
groups=[]; owners={}; report={'stage':'disassemble','groups':[],'runtime_linked':False}
def save():
    (evidence/'link.json').write_text(json.dumps(report,indent=2))
def index(module, folder):
    classes={}
    for p in folder.rglob('*.smali'):
        d=descriptor(p)
        if d in classes: raise ValueError('duplicate class within source dex')
        classes[d]=p
    return classes
try:
    for module in modules:
        owners[module]={}
        with zipfile.ZipFile(root/(module+'.apk')) as apk:
            names=sorted((n for n in apk.namelist() if re.fullmatch(r'classes[0-9]*\.dex',n)),key=lambda n:int(n[7:-4] or '1'))
            for name in names:
                folder=work/module/name; folder.mkdir(parents=True)
                d=folder/'original.dex'; d.write_bytes(apk.read(name))
                src=folder/'smali'
                tool('baksmali.jar','disassemble','--api',34,'--jobs',2,'--output',src,d)
                classes=index(module,src)
                assert set(classes)==dex_defs(d.read_bytes()),'Original descriptor mismatch'
                assert not set(classes)&set(owners[module]),'Source module duplicate'
                owners[module].update(classes)
                groups.append((module,name,folder,classes))
                report['groups'].append({'module':module,'source_dex':name,'classes':len(classes),'status':'disassembled'})
                save()
                print('DISASSEMBLED',module,name,len(classes),flush=True)
    assert len(groups)==17
    assert [len(owners[m]) for m in modules]==[75013,41135,15977]
    def pkg(d):return d[1:-1].rpartition('/')[0]
    counts=collections.Counter(d for o in owners.values() for d in o)
    assert sum(v>1 for v in counts.values())==20439
    maps={}
    for m in modules[1:]:
        other=set().union(*(owners[x] for x in modules if x!=m))
        packages={pkg(d) for d in set(owners[m])&other}
        maps[m]={d:'Lhitel/tvpair/'+m+'/'+d[1:] for d in owners[m] if pkg(d) in packages}
    assert [len(maps[m]) for m in modules[1:]]==[25761,13227]
    seen=set()
    for m in modules:
        target={maps.get(m,{}).get(d,d) for d in owners[m]}
        assert len(target)==len(owners[m]) and not target&seen
        seen|=target
    (work/'class-address-map.json').write_text(json.dumps(maps,indent=2))
    report.update(stage='rewrite',source_classes=sum(map(len,owners.values())),collision_count=20439,relocated_classes={m:len(v) for m,v in maps.items()},candidate_duplicate_classes=0)
    save()
    # Static namespace/resource link candidate; preserve all original classes.
    # No changes to authentication, integrity checks, trading authorization or transaction logic.
    pattern=re.compile(r'L[^\s;<>:"\x27(),{}\[\]]+(?=[;<])')
    quoted=re.compile(r'"([^"\\\n]*)"')
    native_classes=0; rewrites=0; literal_changes=0
    report['framework_stub_declarations_relocated']=0
    for module,name,folder,classes in groups:
        if module=='tradingview':continue
        mapping=maps[module]
        platform_stubs={d for d in mapping if d.startswith('Landroid/') and not d.startswith('Landroid/support/')}
        report['framework_stub_declarations_relocated']=sum(len([d for d in mm if d.startswith('Landroid/') and not d.startswith('Landroid/support/')]) for mm in maps.values())
        dm={d[:-1]:v[:-1] for d,v in mapping.items() if d not in platform_stubs}
        literals={}
        for d,v in mapping.items():
            if d in platform_stubs:continue
            literals[d[1:-1]]=v[1:-1]
            literals[d[1:-1].replace('/','.')]=v[1:-1].replace('/','.')
        for old,p in classes.items():
            s=p.read_text(encoding='utf-8')
            if old in mapping and re.search(r'^\.method [^\n]*\bnative\b',s,re.M):native_classes+=1
            def repl(m):
                global rewrites
                v=dm.get(m.group(),m.group())
                rewrites+=v!=m.group()
                return v
            def lit(m):
                global literal_changes
                v=literals.get(m.group(1),m.group(1))
                literal_changes+=v!=m.group(1)
                return '"'+v+'"'
            t=quoted.sub(lit,pattern.sub(repl,s))
            if old in platform_stubs:
                t,n=re.subn(r'^(\.class[ \t]+(?:[^\r\n]*[ \t]+)?)'+re.escape(old)+r'(?=[ \t]*\r?$)',lambda m:m[1]+mapping[old],t,count=1,flags=re.M)
                assert n==1,old
            if old=='Landroidx/core/app/CoreComponentFactory;':
                assert '.super Landroid/app/AppComponentFactory;' in t,'Platform factory superclass changed'
            t=resource_relink.rewrite(t,resource_ids[module],resource_counts,unknown_resources,0x01000000 if module=='kiwoom_s' else 0x02000000)
            if t!=s:p.write_text(t,encoding='utf-8')
            assert descriptor(p)==mapping.get(old,old)
    report.update(stage='assemble',symbolic_descriptor_rewrites=rewrites,exact_class_literal_rewrites=literal_changes,relocated_classes_with_native_methods=native_classes)
    report.update(resource_literal_candidate_counts=dict(resource_counts),unrecognized_7f_literal_occurrences=sum(unknown_resources.values()),unrecognized_7f_literal_distinct=len(unknown_resources),resource_literal_semantics_verified=False)
    save()
    outdir=work/'combined-dex';outdir.mkdir()
    seen=set()
    for i,(module,name,folder,classes) in enumerate(groups):
        out=outdir/('classes.dex' if i==0 else f'classes{i+1}.dex')
        tool('smali.jar','assemble','--api',34,'--jobs',2,'--output',out,folder/'smali')
        actual=dex_defs(out.read_bytes());expected={maps.get(module,{}).get(d,d) for d in classes}
        assert actual==expected, 'Compiled descriptor set mismatch'
        assert not actual&seen, 'Duplicate compiled class descriptor'
        seen|=actual
        report['groups'][i].update(status='assembled',output_dex=out.name,output_sha256=hashlib.sha256(out.read_bytes()).hexdigest(),compiled_classes=len(actual),compiled_bytes=out.stat().st_size)
        save()
        print('ASSEMBLED',module,name,'->',out.name,len(actual),flush=True)
    assert len(seen)==report['source_classes']
    report.update(stage='compiled_multidex_candidate',compiled_classes=len(seen),compiled_dex_files=len(groups),compiled_duplicate_classes=0,resource_ids_relinked_candidate=True,resource_ids_relinked_verified=False,manifest_merged=False,jni_compatibility_verified=False,apk_built=False)
finally:
    save()
    print(json.dumps(report,indent=2),flush=True)
