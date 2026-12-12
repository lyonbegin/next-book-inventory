import zipfile,hashlib,io,subprocess,re,collections,difflib
from pathlib import Path
def sha(x):return hashlib.sha256(x).hexdigest()
with zipfile.ZipFile('original.xapk') as z:
    base=z.read('kr.co.millie.millieshelf.apk')
assert sha(base)=='08150703bbe978c938f3c267fcdaca94b969db609e2e92fdc2fffa2f20f2b3c9'
dex=zipfile.ZipFile(io.BytesIO(base)).read('classes.dex')
Path('a.dex').write_bytes(dex)
def dis(n):
    subprocess.run(['java','-jar','baksmali.jar','disassemble','--api','29','-j','4','-o',n,n+'.dex'],check=True)
    return {str(f.relative_to(n)):f.read_text() for f in Path(n).rglob('*.smali')}
a=dis('a')
subprocess.run(['java','-jar','smali.jar','assemble','--api','29','-j','4','-o','b.dex','a'],check=True)
print('REPRODUCED_HASH',sha(Path('b.dex').read_bytes()))
assert sha(Path('b.dex').read_bytes())=='c315ddc1d4a414c505256f9f44ace3a483e3261706eae7a541b489fe67c729e3'
b=dis('b')
def methods(x):return {m.splitlines()[0].split()[-1]:m for m in re.findall(r'(?ms)^\.method .*?^\.end method',x)}
def clean(x):
    return [v.strip() for v in x.splitlines() if v.strip() and not v.strip().startswith(('#','.line ','.local ','.end local ','.restart local ','.prologue','.epilogue','.source '))]
def norm(x):
    labels={}
    return [re.sub(r':(?:cond|goto|try_start|try_end|catch|catchall|array|pswitch|sswitch|pswitch_data|sswitch_data)_[0-9a-f]+',lambda m:labels.setdefault(m.group(),':L'+str(len(labels))),v.replace('const-string/jumbo ','const-string ')) for v in clean(x)]
counts=collections.Counter()
for k in sorted(a):
    x,y=methods(a[k]),methods(b[k])
    assert x.keys()==y.keys()
    for n in x:
        u,v=x[n],y[n]
        result='same' if u==v else 'debug' if clean(u)==clean(v) else 'encoding' if norm(u)==norm(v) else 'review'
        counts[result]+=1
        if k.endswith('/ApplicationMain.smali') or result=='review':
            delta=collections.Counter()
            for t in difflib.ndiff(u.splitlines(),v.splitlines()):
                if t[0] in '+-' and t[2:].strip():
                    tag=t[2:].strip().split()[0]
                    delta[t[0]+('label' if tag.startswith(':') else tag[:24])]+=1
            print('DETAIL',k.split('/')[-1],n,result,dict(delta))
print('TOTALS',dict(counts))
