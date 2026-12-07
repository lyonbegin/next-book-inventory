"""Original module ownership inventory. No code execution or APK modification."""
import ast,collections,hashlib,json,pathlib,re,sys,zipfile,xml.etree.ElementTree as ET
root=pathlib.Path(sys.argv[1])
out=root/'isolation-inventory';out.mkdir(exist_ok=True)
def functions(path):
    tree=ast.parse(pathlib.Path(path).read_text())
    # Only select existing parser functions and standard-library imports.
    tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) or isinstance(n,ast.Import) and all(x.name!='resource_relink' for x in n.names)]
    ns={};exec(compile(tree,path,'exec'),ns);return ns
dex_defs=functions('airbnb-zaritalk-ci/link_dex.py')['dex_defs']
entries=functions('airbnb-zaritalk-ci/prepare_inputs.py')['entries']
A='{http://schemas.android.com/apk/res/android}'
owners={}; reports={}
for owner,count,resource_count,package in [('airbnb',124024,22120,'com.airbnb.android'),('zaritalk',78691,8543,'com.callbus.zaritalk')]:
    apk=root/(owner+'.apk')
    manifest=ET.parse(root/(owner+'-decoded')/'AndroidManifest.xml').getroot()
    assert manifest.get('package')==package
    app=manifest.find('application'); assert app is not None
    classes={}
    with zipfile.ZipFile(apk) as z:
        dex_names=sorted(n for n in z.namelist() if re.fullmatch(r'classes[0-9]*\.dex',n))
        for n in dex_names:
            for c in dex_defs(z.read(n)):
                assert c not in classes,(owner,c)
                classes[c]=n
        rs=entries(z.read('resources.arsc'))
        assert len(classes)==count and len(rs)==resource_count and all(i>>24==0x7f for i in rs)
        (out/(owner+'-classes.tsv')).write_text(''.join(c+'\t'+classes[c]+'\n' for c in sorted(classes)),encoding='utf-8',errors='surrogatepass')
        (out/(owner+'-resources.tsv')).write_text(''.join(f'{i:08x}\t{t}\t{n}\n' for i,(t,n) in sorted(rs.items())),encoding='utf-8',errors='surrogatepass')
        # ZIP entry ownership including service metadata and original assets, not only DEX.
        files={}
        for i in z.infolist():
            if i.is_dir():continue
            assert i.filename not in files
            h=hashlib.sha256()
            with z.open(i) as f:
                for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
            files[i.filename]={'sha256':h.hexdigest(),'bytes':i.file_size}
        (out/(owner+'-files.json')).write_text(json.dumps(files,ensure_ascii=True))
        components=[]
        for e in app:
            if e.tag not in ('activity','activity-alias','provider','service','receiver'):continue
            components.append({'type':e.tag,'attributes':dict(e.attrib),'xml':ET.tostring(e,encoding='unicode')})
        services={n:z.read(n).decode('utf8','replace').splitlines() for n in files if n.startswith('META-INF/services/')}
        native=[n for n in files if n.startswith('lib/') and n.endswith('.so')]
        report={'package':package,'dex':len(dex_names),'classes':len(classes),'resource_ids':len(rs),'resource_package':'0x7f','components':len(components),'application':app.get(A+'name'),'factory':app.get(A+'appComponentFactory'),'manifest_attributes':dict(manifest.attrib),'application_attributes':dict(app.attrib),'service_registrations':services,'native_files':native,'assets':sum(n.startswith('assets/') for n in files),'split_metadata':[dict(e.attrib) for e in app.findall('meta-data') if 'split' in (e.get(A+'name') or '').lower()],'capsule_layout':{'original_apk':owner+'/base.apk','class_index':owner+'-classes.tsv','resource_index':owner+'-resources.tsv','proposed_process':':'+owner,'proposed_storage_root':'modules/'+owner,'original_application_execution_verified':False}}
        (out/(owner+'-components.json')).write_text(json.dumps(components,ensure_ascii=True,indent=2))
        (out/(owner+'-contract.json')).write_text(json.dumps(report,ensure_ascii=True,indent=2))
        reports[owner]=report
        owners[owner]=set(classes)
    print('ORIGINAL_OWNER',owner,'dex',len(dex_names),'classes',len(classes),'resources',len(rs),'components',len(components),'spi',len(services),'native',len(native),'assets',report['assets'],flush=True)
    print('ORIGINAL_INITIALIZATION',owner,report['application'],report['factory'],flush=True)
shared=owners['airbnb']&owners['zaritalk']
assert len(shared)==907
(out/'shared-names.tsv').write_text(''.join(n+'\tairbnb\tzaritalk\n' for n in sorted(shared)),encoding='utf8',errors='surrogatepass')
summary={'scope':'original base APK ownership only','owners':reports,'shared_class_names':len(shared),'class_names_rewritten':0,'resource_ids_rewritten':0,'original_classloader_runtime_verified':False,'original_ui_verified':False,'required_splits_verified':False,'installable':False}
(out/'summary.json').write_text(json.dumps(summary,ensure_ascii=True,indent=2))
print('ORIGINAL_OWNER_INVENTORY_PASS',sum(len(v) for v in owners.values()),'shared_names',len(shared),'rewritten_names=0 rewritten_resource_ids=0',flush=True)
