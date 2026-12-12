"""Static comparison only. Do not launch Android or publish APKs."""
from pathlib import Path
import hashlib, io, json, os, re, subprocess, zipfile
from manifest_tools import parse

def sha(data):
    return hashlib.sha256(data).hexdigest()

def compare(name,a,b):
    print('COMPARE', name, 'SAME' if a==b else 'DIFF',sha(a),sha(b))

def metadata(z, label):
    nodes=parse(z.read('AndroidManifest.xml'))[-1]
    for _,t,k,a in nodes:
        if t!=258: continue
        if k in ('manifest','application') or (k=='activity' and 'millieshelf.kotlin.ui.intro.IntroActivity' in str(a.get('name'))):
            print('MANIFEST',label,k,{n:a[n] for n in ('package','name','appComponentFactory','extractNativeLibs','process','exported','theme') if n in a})

def disassemble(data,label):
    path=Path('work')/label
    dex=path.with_suffix('.dex')
    dex.write_bytes(data)
    subprocess.run(['java','-Xmx3g','-jar','work/build/baksmali.jar','disassemble','--api','29','-j','4','-o',path,dex],check=True)
    return {str(f.relative_to(path)):f.read_bytes() for f in path.rglob('*.smali')}

outer=zipfile.ZipFile('work/Kyobo_Four_Trial_ARM64.apk')
source=zipfile.ZipFile('input/millie.xapk')
root='assets/modules/millie/'
for name in source.namelist():
    if not name.endswith('.apk'):continue
    raw=source.read(name)
    mod=outer.read(root+name)
    compare(name,raw,mod)
    if name=='base.apk':
        original=zipfile.ZipFile(io.BytesIO(raw))
        merged=zipfile.ZipFile(io.BytesIO(mod))
    if 'arm64' in name:
        arch=zipfile.ZipFile(io.BytesIO(raw))
        for lib in arch.namelist():
            if not lib.endswith('.so'):continue
            loc=root+'native/'+lib if root+'native/'+lib in outer.namelist() else lib
            compare(loc,arch.read(lib),outer.read(loc))
for z,label in [(original,'original'),(merged,'embedded'),(outer,'installed')]:
    metadata(z,label)
before,after=set(original.namelist()),set(merged.namelist())
print('ARCHIVE_DELTA',len(before-after),len(after-before),sorted(before-after)[:6])
changed=[]
for name in sorted(before&after):
    if re.fullmatch(r'classes\d*\.dex|resources\.arsc|AndroidManifest\.xml',name):
        compare(name,original.read(name),merged.read(name))
    elif original.read(name)!=merged.read(name):changed.append(name)
print('OTHER_CHANGED',len(changed))
a,b=[disassemble(z.read('classes.dex'),label) for z,label in [(original,'original'),(merged,'embedded')]]
print('FIRST_DEX_CLASSES',len(a),len(b),len(a.keys()^b.keys()),sum(a[n]!=b[n] for n in a.keys()&b.keys()))
for cls in ('ApplicationMain','D'):
    key='android/support/v4/soft/'+cls+'.smali'
    compare(cls,a[key],b[key])
    def methods(raw):
        return {m.splitlines()[0].split()[-1].decode():m for m in re.findall(rb'(?ms)^\.method .*?^\.end method',raw)}
    x,y=methods(a[key]),methods(b[key])
    print('METHOD_SUMMARY',cls,len(x),len(y),sum(x[n]==y[n] for n in x.keys()&y.keys()),len(x.keys()^y.keys()))
    for n in sorted(x.keys()&y.keys()):
        if x[n]!=y[n] or n.startswith(('<init>','<clinit>','attachBaseContext(','onCreate(','lII(','multiDex(')):
            compare(cls+'.'+n,x[n],y[n])
