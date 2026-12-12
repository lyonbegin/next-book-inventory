"""Generate per-module bindings and use the same resource literal pass as Store."""
import json, re, subprocess, sys, tempfile, zipfile
from pathlib import Path
from manifest_tools import parse
from pool_check import ROOT, Table

def bindings(work):
    table=Table((work/'willa/resources.arsc').read_bytes())
    rows=[]
    for owner,prefix,probe,label in [('millie','ks_millie_','app_name','밀리의 서재'),
                                     ('willa','ks_welaaa_','google_app_id','윌라')]:
        manifest=(work/owner/'store-manifest.xml').read_bytes()
        app=next(a for _,t,tag,a in parse(manifest)[-1] if t==0x102 and tag=='application')
        def rid(key):
            v=app.get(key)
            if v is None:return 0
            if not isinstance(v,tuple) or v[0]!=1:raise ValueError((owner,key,v))
            if v[1] and v[1]>>24==127:assert v[1] in table.entries
            return v[1]
        name=prefix+probe
        ids=[k for k,v in table.entries.items() if v==name and table.types.names[((k>>16)&255)-1]=='string']
        assert len(ids)==1,(name,ids)
        rows.append((name,hex(ids[0]),hex(rid('theme')),hex(rid('icon')),json.dumps(label)))
        print('STORE_STYLE_POOL',owner,rows[-1],flush=True)
    src="""package kr.reader.unified;
final class GuestPool {
    static boolean millie(String o){
        if("millie".equals(o))return true;
        if("willa".equals(o))return false;
        throw new IllegalArgumentException(o);
    }
    static String probe(String o){return millie(o)?"%s":"%s";}
    static int id(String o){return millie(o)?%s:%s;}
    static ModuleResources create(android.content.Context base,ModuleFiles files){
        String o=files.owner;
        if(millie(o))return new ModuleResources(base,files,probe(o),"string",id(o),%s,%s,%s);
        return new ModuleResources(base,files,probe(o),"string",id(o),%s,%s,%s);
    }
}
"""%(rows[0][0],rows[1][0],rows[0][1],rows[1][1],*rows[0][2:],*rows[1][2:])
    (work/'src/GuestPool.java').write_text(src)

def rebuild(work,modules,bt):
    for tool in ['baksmali','smali']:
        jar=work/(tool+'.jar')
        subprocess.run(['curl','-fsSL','--retry','3','--max-time','120',
            'https://github.com/baksmali/smali/releases/download/3.0.10/'+tool+'-3.0.10-fat-release.jar',
            '-o',jar],check=True)
    def run(*args):
        subprocess.run([str(v) for v in args],check=True)
    for owner,parts in modules.items():
        name,source=parts[0]
        assert name=='base.apk'
        target=work/(owner+'-pool.apk')
        mapping=work/owner/'id-map.json'
        count=0
        with zipfile.ZipFile(source) as src,zipfile.ZipFile(target,'w') as out:
            for entry in src.infolist():
                n=entry.filename
                if re.match(r'^META-INF/(MANIFEST\.MF|[^/]+\.(SF|RSA|DSA|EC))$',n,re.I):continue
                if not re.fullmatch(r'classes[0-9]*\.dex',n):
                    out.writestr(n,src.read(entry),compress_type=entry.compress_type)
                    continue
                with tempfile.TemporaryDirectory(dir=work) as td:
                    d=Path(td); code=d/'code'; dex=d/n
                    dex.write_bytes(src.read(entry))
                    print('STORE_DEX_MAP',owner,n,flush=True)
                    run('java','-Xmx3g','-jar',work/'baksmali.jar','disassemble','--api','29','-j','4','-o',code,dex)
                    report=work/owner/(n+'.json')
                    run(sys.executable,ROOT/'store-id-trial/remap.py','smali',code,mapping,report)
                    tokens=json.loads(report.read_text()).get('tokens',0)
                    count+=tokens
                    if owner=='millie' and not tokens:
                        out.write(dex,n,compress_type=entry.compress_type)
                        print('MILLIE_DEX_ORIGINAL',n,flush=True)
                        continue
                    run('java','-Xmx3g','-jar',work/'smali.jar','assemble','--api','29','-j','4','-o',d/'pool.dex',code)
                    out.write(d/'pool.dex',n,compress_type=entry.compress_type if owner=='millie' else zipfile.ZIP_DEFLATED)
        assert count>0,owner
        print('STORE_DEX_MAPPED',owner,count,flush=True)
        if owner=='millie':
            aligned=work/'millie-pool-aligned.apk'
            run(bt/'zipalign','-P','16','-f','4',target,aligned)
            run(bt/'zipalign','-c','-P','16','4',aligned)
            with zipfile.ZipFile(source) as original,zipfile.ZipFile(aligned) as result:
                for item in original.infolist():
                    if re.fullmatch(r'classes[0-9]*\.dex',item.filename):
                        assert result.getinfo(item.filename).compress_type==item.compress_type
                        if not json.loads((work/owner/(item.filename+'.json')).read_text()).get('tokens',0):
                            assert original.read(item.filename)==result.read(item.filename)
            print('MILLIE_INNER_APK_ALIGNMENT_AND_DEX_LAYOUT_VERIFIED',flush=True)
            target=aligned
        parts[0]=(name,target)
