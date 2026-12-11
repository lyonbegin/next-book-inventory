#!/usr/bin/env python3
'''Reproduce the local signed Qanda/Pulda integration candidate using private APKs.'''
import argparse,base64,gzip,hashlib,json,re,shutil,subprocess,sys,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent
if not (HERE/'runtime.py').exists():
    raw=gzip.decompress(base64.b64decode((HERE/'runtime.py.gz.b64').read_text()))
    assert hashlib.sha256(raw).hexdigest()=='26cf9fa08b389c76098daf319fdaeb6c856d54a1ddec3e1da8a73eea3c196a52'
    (HERE/'runtime.py').write_bytes(raw)
import prepare,pool,runtime
def run(args,log):
    runtime.run(args,log)
def main():
    p=argparse.ArgumentParser()
    for k in ('qanda','pulda','work','core','sdk','keystore'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    w=a.work.resolve();w.mkdir(parents=True,exist_ok=True)
    if any(w.iterdir()):raise SystemExit('Use a new empty work directory')
    core=a.core.resolve();sdk=a.sdk.resolve();ev=w/'evidence';ev.mkdir()
    q=prepare.checked_zip('Qanda',a.qanda,w)
    u=w/'Pulda/splits';u.mkdir(parents=True)
    for n,h in prepare.EXPECTED['Pulda'].items():
        dst=u/n;shutil.copyfile(a.pulda/n,dst)
        assert prepare.digest(dst)==h,n
        with zipfile.ZipFile(dst) as z:assert z.testzip() is None
    old={}
    for label,d in [('Qanda',q),('Pulda',u)]:
        app=w/label;single=app/'single.apk';inventory={}
        for f in sorted(d.glob('*.apk')):
            with zipfile.ZipFile(f) as z:
                if 'resources.arsc' not in z.namelist():continue
            log=ev/(label+'-'+f.stem+'-resources.txt')
            run([sdk/'aapt2','dump','resources',f],log)
            for k,v in prepare.resource_ids(log.read_text()).items():
                if k in inventory:assert inventory[k]==v
                inventory[k]=v
        run(['java','-Xmx3g','-jar',core/'APKEditor.jar','m','-i',d,'-o',single],ev/(label+'-apkeditor.log'))
        dump=ev/(label+'-single-resources.txt');run([sdk/'aapt2','dump','resources',single],dump)
        got=prepare.resource_ids(dump.read_text())
        assert {k:v for k,v in inventory.items() if v!='xml/splits0'}==got
        before=prepare.payloads(sorted(d.glob('*.apk')));after=prepare.payloads([single])
        assert all(after.get(k)==v for k,v in before.items())
        old[label]=got
    q=w/'Qanda/single.apk';u=w/'Pulda/single.apk';pd=w/'pool'
    pool.plan(q,u,pd)
    report=runtime.merge_manifest(runtime.read_apk(q,'AndroidManifest.xml'),(pd/'pulda-manifest.xml').read_bytes(),ev)
    for label,f in [('Qanda',q),('Pulda',u)]:
        d=w/label/'dex';d.mkdir()
        with zipfile.ZipFile(f) as z:
            for n in z.namelist():
                if re.fullmatch(r'classes\d*\.dex',n):z.extract(n,d)
    h=w/'Qanda/dex/classes4.dex'
    hs=w/'host-smali';run(['java','-Xmx3g','-jar',core/'baksmali.jar','disassemble','--api','29','-j','4','-o',hs,h],ev/'host-baksmali.log')
    runtime.patch_host(hs)
    hd=w/'host-patched.dex';run(['java','-Xmx3g','-jar',core/'smali.jar','assemble','--api','29','-j','4','-o',hd,hs],ev/'host-smali.log')
    ms=w/'Pulda/smali';ms.mkdir()
    for d in sorted((w/'Pulda/dex').glob('*.dex')):
        run(['java','-Xmx3g','-jar',core/'baksmali.jar','disassemble','--api','29','-j','4','-o',ms/d.stem,d],ev/(d.stem+'-baksmali.log'))
    remap=SOURCE/'store-id-trial/remap.py'
    run([sys.executable,remap,'smali',ms,pd/'id-map.json',ev/'dex-resource-remap.json'],ev/'remap.log')
    run([sys.executable,remap,'check',ms,pd/'id-map.json',ev/'dex-old-id-check.json'],ev/'remap-check.log')
    runtime.patch_module(ms,report,ev)
    md=w/'Pulda/runtime-dex';md.mkdir()
    for d in sorted(ms.iterdir()):
        run(['java','-Xmx3g','-jar',core/'smali.jar','assemble','--api','29','-j','4','-o',md/(d.name+'.dex'),d],ev/(d.name+'-smali.log'))
    mapping={int(k,16):int(v,16) for k,v in json.loads((pd/'id-map.json').read_text()).items()}
    probe=next((v.split('/')[1],mapping[k]) for k,v in old['Pulda'].items() if v=='string/abc_action_bar_up_description')
    src=w/'bridge-src';runtime.java_sources(report,src,pd,probe)
    bc=w/'bridge-classes';bc.mkdir()
    run(['javac','--release','8','-cp',sdk/'android.jar','-d',bc,*sorted(src.glob('*.java'))],ev/'javac.log')
    jar=w/'bridge.jar';run(['jar','cf',jar,'-C',bc,'.'],ev/'jar.log')
    bd=w/'bridge-dex';bd.mkdir()
    run([sdk/'d8','--lib',sdk/'android.jar','--min-api','29','--output',bd,jar],ev/'d8.log')
    out=w/'output';out.mkdir()
    runtime.package(q,u,pd,hd,h.name,md,bd/'classes.dex',out/'unsigned.apk',ev)
    run([sdk/'zipalign','-P','16','-f','4',out/'unsigned.apk',out/'aligned.apk'],ev/'zipalign.log')
    key=a.keystore.resolve()
    if not key.exists():
        key.parent.mkdir(parents=True,exist_ok=True)
        run(['keytool','-genkeypair','-keystore',key,'-storepass','android','-keypass','android','-alias','debug','-dname','CN=Pulda Qanda integration local debug','-keyalg','RSA','-keysize','2048','-validity','3650'],ev/'keytool.log')
    final=out/'Qanda_Pulda_Integrated_Debug.apk'
    run([sdk/'apksigner','sign','--ks',key,'--ks-pass','pass:android','--key-pass','pass:android','--out',final,out/'aligned.apk'],ev/'sign.log')
    run([sdk/'apksigner','verify','--verbose',final],ev/'signature.txt')
    run([sdk/'zipalign','-c','-P','16','4',final],ev/'alignment.txt')
    run([sdk/'aapt2','dump','badging',final],ev/'badging.txt')
    run([sdk/'aapt2','dump','xmltree','--file','AndroidManifest.xml',final],ev/'manifest.txt')
    assert sum('android.intent.category.LAUNCHER' in l for l in (ev/'manifest.txt').read_text().splitlines())==1
    run([sdk/'aapt2','dump','resources',final],ev/'resources.txt')
    expected={**old['Qanda'],**{mapping[k]:v.split('/')[0]+'/pq_pulda_'+v.split('/',1)[1] for k,v in old['Pulda'].items()}}
    assert prepare.resource_ids((ev/'resources.txt').read_text())==expected
    (ev/'sha256.txt').write_text(prepare.digest(final)+'  '+final.name+'\n')
    print('STATIC_BUILD_COMPLETE',final,'EMULATOR_TEST_NOT_RUN')
if __name__=='__main__':main()
