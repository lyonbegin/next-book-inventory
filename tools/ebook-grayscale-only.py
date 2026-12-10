#!/usr/bin/env python3
"""Recolor original UI resource bitmaps and typed Android colors only. No DEX or manifest edits."""
import argparse, collections, copy, hashlib, io, json, pathlib, re, struct, zipfile, zlib
from PIL import Image, ImageOps, ImageSequence
u16=lambda a,p:struct.unpack_from('<H',a,p)[0]
u32=lambda a,p:struct.unpack_from('<I',a,p)[0]
def gray(v):
    r,g,b=(v>>16)&255,(v>>8)&255,v&255
    l=(299*r+587*g+114*b+500)//1000
    return (v&0xff000000)|(l<<16)|(l<<8)|l

def color_value(a,p):
    if p+8<=len(a) and u16(a,p)==8 and 0x1c<=a[p+3]<=0x1f:
        old=u32(a,p+4);new=gray(old)
        if new!=old:struct.pack_into('<I',a,p+4,new);return 1
    return 0

def walk(a,start,end):
    p=start
    while p<end:
        assert p+8<=end
        typ,head,size=struct.unpack_from('<HHI',a,p)
        assert 8<=head<=size and p+size<=end,(hex(typ),p,size,end)
        yield typ,p,head,size
        p+=size
    assert p==end

def xml_colors(raw):
    if len(raw)<8 or u16(raw,0)!=3:return raw,0
    a=bytearray(raw);c=0
    for typ,p,head,size in walk(a,u16(a,2),len(a)):
        if typ!=0x102:continue
        base=p+head;start=u16(a,base+8);stride=u16(a,base+10);count=u16(a,base+12)
        assert stride>=20 and base+start+count*stride<=p+size
        for j in range(count):c+=color_value(a,base+start+j*stride+12)
    return bytes(a),c

def table_colors(raw):
    if len(raw)<12 or u16(raw,0)!=2:return raw,0
    a=bytearray(raw);changed=0
    for typ,p,head,size in walk(a,u16(a,2),len(a)):
        if typ!=0x200:continue
        for t,q,h,z in walk(a,p+head,p+size):
            if t!=0x201:continue
            flags=a[q+9];cnt=u32(a,q+12);start=u32(a,q+16)
            assert h<=start<=z
            if flags&1:offsets=[u16(a,q+v+2)*4 for v in range(h,start-3,4)]
            elif flags&2:offsets=[u16(a,q+v)*4 for v in range(h,min(start,h+cnt*2),2) if u16(a,q+v)!=0xffff]
            else:offsets=[u32(a,q+v) for v in range(h,min(start,h+cnt*4),4) if u32(a,q+v)!=0xffffffff]
            for off in set(offsets):
                pos=q+start+off
                assert pos+8<=q+z
                sz=u16(a,pos);fl=u16(a,pos+2)
                assert not fl&8,'Unexpected compact entry; stop instead of changing unknown format'
                if fl&1:
                    n=u32(a,pos+12);assert pos+sz+n*12<=q+z
                    for j in range(n):changed+=color_value(a,pos+sz+12*j+4)
                elif sz>=8:changed+=color_value(a,pos+sz)
    return bytes(a),changed

def png_chunks(raw):
    i=8
    while i<len(raw):
        n=struct.unpack_from('>I',raw,i)[0];assert i+n+12<=len(raw)
        yield raw[i+4:i+8],raw[i+8:i+8+n];i+=n+12

def png_pack(t,d):return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d)&0xffffffff)
def image_gray(raw,name):
    with Image.open(io.BytesIO(raw)) as im:
        frames=[];times=[];old_alpha=[];size=im.size;loop=im.info.get('loop',0);same=True
        for f in ImageSequence.Iterator(im):
            rgba=f.convert('RGBA');r,g,b,alpha=rgba.split();same &= r.tobytes()==g.tobytes()==b.tobytes();old_alpha.append(alpha.tobytes());lum=ImageOps.grayscale(rgba)
            frames.append(Image.merge('RGBA',(lum,lum,lum,alpha)));times.append(f.info.get('duration',100))
    if same:return raw
    out=io.BytesIO();suf=pathlib.Path(name).suffix.lower()
    if suf=='.png':
        frames[0].save(out,format='PNG');new=out.getvalue();special=[]
        for t,d in png_chunks(raw):
            if t in (b'npTc',b'npLb',b'npOl',b'npRm'):
                if t==b'npTc':
                    d=bytearray(d);n=d[3];start=len(d)-n*4;assert start>=32
                    for off in range(start,len(d),4):
                        v=struct.unpack_from('>I',d,off)[0]
                        if v not in (0,1):struct.pack_into('>I',d,off,gray(v))
                    d=bytes(d)
                special.append((t,d))
        imdata=new[:8]+b''.join(png_pack(t,d)+(b''.join(png_pack(x,y) for x,y in special) if t==b'IHDR' else b'') for t,d in png_chunks(new))
        # Preserve every serialized nine-patch geometry byte, not just dimensions.
        before=dict(png_chunks(raw));after=dict(png_chunks(imdata))
        for t,d in special:
            assert after[t]==d
            if t==b'npTc':assert before[t][:len(d)-d[3]*4]==d[:len(d)-d[3]*4]
    elif suf=='.gif':
        frames[0].save(out,format='GIF',save_all=True,append_images=frames[1:],loop=loop,duration=times,disposal=2);imdata=out.getvalue()
    elif suf=='.webp':
        frames[0].save(out,format='WEBP',lossless=True,save_all=len(frames)>1,append_images=frames[1:],duration=times,loop=loop);imdata=out.getvalue()
    else:
        frames[0].convert('L').save(out,format='JPEG',quality=95);imdata=out.getvalue()
    with Image.open(io.BytesIO(imdata)) as im:
        result=list(ImageSequence.Iterator(im));assert len(result)==len(frames),(name,len(result),len(frames))
        for idx,f in enumerate(ImageSequence.Iterator(im)):
            assert f.size==size
            r,g,b,alpha=f.convert('RGBA').split();assert r.tobytes()==g.tobytes()==b.tobytes(),name
            assert alpha.tobytes()==old_alpha[idx],('alpha changed',name,idx)
    return imdata

def signature(n):return bool(re.fullmatch(r'META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))',n,re.I))
def category(n):
    if n=='resources.arsc':return 'table'
    if n.startswith('res/') and n.endswith('.xml'):return 'xml'
    if n.startswith(('res/','assets/','resource/','udk/android/reader/res/')) and n.lower().endswith(('.png','.jpg','.jpeg','.webp','.gif')):return 'image'
    return None

def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=pathlib.Path);p.add_argument('destination',type=pathlib.Path);p.add_argument('report',type=pathlib.Path);args=p.parse_args();args.destination.mkdir(parents=True,exist_ok=True)
    report={}
    for apk in sorted(args.source.glob('*.apk')):
        stats=collections.Counter();changed=[];removed=[];dest=args.destination/apk.name
        with zipfile.ZipFile(apk) as src,zipfile.ZipFile(dest,'w') as out:
            for f in src.infolist():
                n=f.filename;old=src.read(f);new=old;cat=category(n)
                if signature(n):removed.append(n);continue
                if cat=='table':new,k=table_colors(old);stats['table_color_values']+=k
                elif cat=='xml':new,k=xml_colors(old);stats['xml_color_values']+=k
                elif cat=='image' and old: new=image_gray(old,n);stats['bitmaps_checked']+=1
                elif cat=='image':stats['empty_bitmaps']+=1
                if new!=old:assert cat;stats[cat+'_files_changed']+=1;changed.append(n)
                out.writestr(copy.copy(f),new)
        with zipfile.ZipFile(apk) as before,zipfile.ZipFile(dest) as after:
            assert set(after.namelist())==set(before.namelist())-set(removed)
            for n in after.namelist():
                if not category(n):assert before.read(n)==after.read(n),n
                if n=='resources.arsc':assert len(before.read(n))==len(after.read(n))
                if n.endswith('.dex') or n.endswith('.so') or n=='AndroidManifest.xml':stats['protected_payload_entries_identical']+=1
            # Check each typed color location is already grayscale on a second pass.
            for n in changed:
                if category(n)=='table':assert table_colors(after.read(n))[1]==0
                if category(n)=='xml':assert xml_colors(after.read(n))[1]==0
        report[apk.name]={'counts':dict(stats),'changed':changed,'removed_signature_entries':removed};print(apk.name,dict(stats),flush=True)
    assert len(report)==4,report.keys()
    args.report.write_text(json.dumps(report,indent=2))
if __name__=='__main__':main()
