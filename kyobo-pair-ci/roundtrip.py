import sys, pathlib, zipfile, subprocess, json, re, hashlib, struct
root=pathlib.Path(sys.argv[1]); report=pathlib.Path(sys.argv[2])
rows=[]
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def count(p):
    b=p.read_bytes()
    assert b[:4]==b'dex\\n'
    return dict(zip(('strings','types','protos','fields','methods','classes'),(struct.unpack_from('<I',b,x)[0] for x in (56,64,72,80,88,96))))
def run(jar,*args):
    subprocess.run(['java','-Xmx2500m','-jar',str(root/'tools'/jar),*map(str,args)],check=True,stdout=subprocess.DEVNULL)
def catalog(folder):
    result={}
    for p in folder.rglob('*.smali'):
        result[p.relative_to(folder).as_posix()]=sha(p)
    return result
try:
    for module,expected in [('store',2),('ebook',6)]:
        with zipfile.ZipFile(root/(module+'.apk')) as z:
            names=[n for n in z.namelist() if re.fullmatch(r'classes[0-9]*\\.dex',n)]
            assert len(names)==expected,(module,len(names))
            for name in names:
                folder=root/module/name;folder.mkdir(parents=True)
                source=folder/'original.dex';source.write_bytes(z.read(name))
                first=folder/'first';second=folder/'second';out=folder/'roundtrip.dex'
                run('baksmali.jar','disassemble','--api',34,'--jobs',2,'--output',first,source)
                run('smali.jar','assemble','--api',34,'--jobs',2,'--output',out,first)
                run('baksmali.jar','disassemble','--api',34,'--jobs',2,'--output',second,out)
                a,b=catalog(first),catalog(second)
                orig,new=count(source),count(out)
                result={'module':module,'dex':name,'original_sha256':sha(source),'roundtrip_sha256':sha(out),'original_counts':orig,'roundtrip_counts':new,'smali_classes_before':len(a),'smali_classes_after':len(b),'identical_smali_text':sum(a[k]==b[k] for k in a.keys()&b.keys()),'same_class_file_set':set(a)==set(b),'roundtrip_text_equal':a==b}
                rows.append(result)
                report.write_text(json.dumps(rows,indent=2))
                assert result['same_class_file_set'] and orig['classes']==new['classes'], 'Class loss'
                print(module,name,'classes',len(a),'same text',result['identical_smali_text'],flush=True)
    assert len(rows)==8
finally:
    report.write_text(json.dumps(rows,indent=2))
