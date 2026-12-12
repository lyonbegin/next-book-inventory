"""Run the Android bitmap packaging pass with ImageMagick. Validate decoded pixels."""
import os,hashlib,subprocess,io,struct,zipfile,sys,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image,ImageChops,ImageSequence
from collections import Counter
from functools import partial
os.environ['MAGICK_THREAD_LIMIT']='1'
image_ext=('.png','.jpg','.jpeg','.webp','.gif')
def chunks(b):
    p=8
    while p<len(b):
        end=p+12+int.from_bytes(b[p:p+4],'big')
        if end>len(b) or end<=p:raise ValueError('PNG length')
        yield b[p+4:p+8],b[p:end]
        p=end

def special(b):
    return [c for name,c in chunks(b) if name in (b'npTc',b'npLb',b'npOl',b'npRm')]

def transform(raw):
    im=Image.open(io.BytesIO(raw))
    fmt=im.format
    if fmt not in ('PNG','WEBP','JPEG','GIF'):raise ValueError(fmt)
    def grey(f):
        r,g,b=f.convert('RGBA').split()[:3]
        return not ImageChops.difference(r,g).getbbox() and not ImageChops.difference(g,b).getbbox()
    already=all(grey(f) for f in ImageSequence.Iterator(im))
    if already and len(raw)<4096:return raw
    codec={'PNG':['-depth','8','-define','png:compression-level=9','-define','png:exclude-chunk=date,time'],
           'WEBP':['-colorspace','sRGB','-type','TrueColorAlpha','-depth','8','-define','webp:lossless=true'],
           'JPEG':['-quality','92'],'GIF':[]}[fmt]
    args=[shutil.which('magick') or shutil.which('convert'),fmt+':-','-colorspace','Gray','-strip']+codec+[fmt+':-']
    data=subprocess.run(args,input=raw,capture_output=True,check=True).stdout
    if fmt=='PNG':
        extra=special(raw)
        if extra:
            data=data[:8]+b''.join(c+(b''.join(extra) if k==b'IHDR' else b'') for k,c in chunks(data))
            assert special(data)==extra
    if already and len(data)>=len(raw):return raw
    out=Image.open(io.BytesIO(data))
    assert out.format==fmt and im.size==out.size and getattr(im,'n_frames',1)==getattr(out,'n_frames',1)
    if fmt=='GIF':assert im.info.get('loop')==out.info.get('loop')
    for old,new in zip(ImageSequence.Iterator(im), ImageSequence.Iterator(out)):
        if getattr(im,'n_frames',1)>1:assert old.info.get('duration')==new.info.get('duration')
        assert old.convert('RGBA').getchannel('A').tobytes()==new.convert('RGBA').getchannel('A').tobytes()
        assert grey(new)
    return data

def convert(item,cache):
    name,raw=item
    target=cache/hashlib.sha256(raw).hexdigest()
    if not target.exists():
        try:target.write_bytes(transform(raw))
        except Exception as e:
            print('preserving',name,repr(e),flush=True)
            target.write_bytes(raw)
            return 'fallback'
    return 'changed' if raw!=target.read_bytes() else 'same'

def run(apk,cache):
    cache.mkdir(exist_ok=True,parents=True)
    with zipfile.ZipFile(apk) as z:
        items={hashlib.sha256(b).digest():(n,b) for n in z.namelist()
          if n.startswith('res/') and '/ks_' in n and ('/ks_millie_' in n or '/ks_welaaa_' in n)
          and n.lower().endswith(image_ext) and (b:=z.read(n))}
    with ThreadPoolExecutor(max_workers=3) as ex:
        results=Counter(ex.map(partial(convert,cache=cache),items.values()))
    print(results)
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
