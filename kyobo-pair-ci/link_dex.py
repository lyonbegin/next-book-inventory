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
resource_ids=resource_relink.load_ids(root/'resources.zip')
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
    for module in ('store','ebook'):
        owners[module]={}
        with zipfile.ZipFile(root/(module+'.apk')) as apk:
            names=sorted(n for n in apk.namelist() if re.fullmatch(r'classes[0-9]*\.dex',n))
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
    assert len(groups)==8
    collision=set(owners['store'])&set(owners['ebook'])
    def pkg(d):return d[1:-1].rpartition('/')[0]
    packages={pkg(d) for d in collision}
    mapping={d:'Lhitel/kyobopair/ebook/'+d[1:] for d in owners['ebook'] if pkg(d) in packages}
    target_ebook={mapping.get(d,d) for d in owners['ebook']}
    assert len(target_ebook)==len(owners['ebook'])
    assert not target_ebook&set(owners['store'])
    (work/'class-address-map.json').write_text(json.dumps(mapping,indent=2))
    report.update(stage='rewrite',source_classes=sum(map(len,owners.values())),collision_count=len(collision),relocated_packages=len(packages),relocated_classes=len(mapping),candidate_duplicate_classes=0)
    save()
    # Rewrite symbolic descriptors, including generic signatures, and exact quoted class-name literals.
    # Do not guess at numeric resource constants, JNI names, encrypted or dynamically loaded code.
    # Preserve original parent-first Android framework references. Keep duplicate
    # packaged framework stub declarations relocated, but do not redirect callers to stubs.
    platform_stubs={d for d in mapping if d.startswith('Landroid/') and not d.startswith('Landroid/support/')}
    dm={d[:-1]:v[:-1] for d,v in mapping.items() if d not in platform_stubs}
    report['framework_stub_declarations_relocated']=len(platform_stubs)
    pattern=re.compile(r'L[^\s;<>:"\x27(),{}\[\]]+(?=[;<])')
    literals={}
    for d,v in mapping.items():
        if d in platform_stubs: continue
        literals[d[1:-1]]=v[1:-1]
        literals[d[1:-1].replace('/','.')]=v[1:-1].replace('/','.')
    quoted=re.compile(r'"([^"\\\n]*)"')
    native_classes=0; rewrites=0; literal_changes=0; glide_scope_changes=0
    for module,name,folder,classes in groups:
        if module!='ebook': continue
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
                t,n=re.subn(r'^(\.class [^\n]* )'+re.escape(old)+r'
            t=resource_relink.rewrite(t,resource_ids,resource_counts,unknown_resources)
            if t!=s:p.write_text(t,encoding='utf-8')
            assert descriptor(p)==mapping.get(old,old)
    assert glide_scope_changes==1
    report['ebook_glide_marker_changes']=glide_scope_changes
    report.update(stage='assemble',symbolic_descriptor_rewrites=rewrites,exact_class_literal_rewrites=literal_changes,relocated_classes_with_native_methods=native_classes)
    report.update(resource_literal_candidate_counts=dict(resource_counts),unrecognized_7f_literal_occurrences=sum(unknown_resources.values()),unrecognized_7f_literal_distinct=len(unknown_resources),resource_literal_semantics_verified=False)
    save()
    outdir=work/'combined-dex';outdir.mkdir()
    seen=set()
    for i,(module,name,folder,classes) in enumerate(groups):
        out=outdir/('classes.dex' if i==0 else f'classes{i+1}.dex')
        tool('smali.jar','assemble','--api',34,'--jobs',2,'--output',out,folder/'smali')
        actual=dex_defs(out.read_bytes());expected={mapping.get(d,d) if module=='ebook' else d for d in classes}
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
,lambda m:m[1]+mapping[old],t,count=1,flags=re.M)
                assert n==1,old
            if old=='LV1/d;':
                t,n=re.subn(r'(^\s*const-string(?:/jumbo)?\s+[vp]\d+,\s*)"GlideModule"(\s*(?:#.*)?$)',r'\1"KyoboPairEbookGlideModule"\2',t,flags=re.M)
                assert n==1,('Glide module parser marker',n)
                glide_scope_changes+=n
            if old=='Landroidx/core/app/CoreComponentFactory;':
                assert '.super Landroid/app/AppComponentFactory;' in t,'Platform factory superclass changed'
            t=resource_relink.rewrite(t,resource_ids,resource_counts,unknown_resources)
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
        actual=dex_defs(out.read_bytes());expected={mapping.get(d,d) if module=='ebook' else d for d in classes}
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
