#!/usr/bin/env python3
import hashlib,json,struct,sys,zipfile,re
from pathlib import Path
from manifest_tools import parse,make_pool,NIL
src, parts, output, dex, evidence=map(Path,sys.argv[1:])
def patch_manifest(b):
    hc,hs,hd,hm,hn=parse(b)
    def idx(s,rid=0):
        for i,v in enumerate(hs):
            if v==s and (hm[i] if i<len(hm) else 0)==rid:return i
        i=len(hs);hs.append(s);raw=s.encode("utf-16le");hd.append(struct.pack("<H",len(raw)//2)+raw+b"\0\0")
        if rid:hm.extend([0]*(i+1-len(hm)));hm[i]=rid
        return i
    ns=idx("http://schemas.android.com/apk/res/android");tag=idx("activity")
    name="kr.reader.unified.NotebookProbeActivity"
    assert not any(a.get("name")==name for _,_,_,a in hn)
    data=[]
    for attr,rid,typ,val in [("name",0x01010003,3,name),("exported",0x01010010,18,0),("process",0x01010011,3,":notebookprobe")]:
        ai=idx(attr,rid);v=idx(val) if typ==3 else val
        data.append((rid,struct.pack("<IIIHBBI",ns,ai,v if typ==3 else NIL,8,0,typ,v)))
    raw=b"".join(x[1] for x in sorted(data))
    start=struct.pack("<HHI",0x102,16,36+len(raw))+struct.pack("<IIIIHHHHHH",0,NIL,NIL,tag,20,20,len(data),0,0,0)+raw
    end=struct.pack("<HHIIIII",0x103,16,24,0,NIL,NIL,tag)
    insert=next(i for i,t,tag,a in hn if t==0x103 and tag=="application")
    out=[]
    for i,(t,x) in enumerate(hc):
        if i==insert:out.extend([start,end])
        if t==1:x=make_pool(hd)
        elif t==0x180:x=struct.pack("<HHI",0x180,8,8+4*len(hm))+struct.pack("<"+"I"*len(hm),*hm)
        out.append(x)
    body=b"".join(out);result=struct.pack("<HHI",3,8,len(body)+8)+body
    _,_,_,_,after=parse(result)
    orig=[x[1:] for x in hn];new=[x[1:] for x in after]
    j=next(i for i,x in enumerate(new) if x[0]==0x102 and x[2].get("name")==name)
    assert new[j][2]=={"name":name,"exported":(18,0),"process":":notebookprobe"}
    assert new[:j]+new[j+2:]==orig
    return result
def sign_meta(n):return n=="stamp-cert-sha256" or bool(re.match(r"^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$",n,re.I))
files=[parts/n for n in ("base.apk","split_config.arm64_v8a.apk","split_config.xxhdpi.apk")]
assert all(f.is_file() for f in files)
inventory="".join(f"{f.name}\t{hashlib.sha256(f.read_bytes()).hexdigest()}\n" for f in files)
with zipfile.ZipFile(src) as a,zipfile.ZipFile(output,"w") as b:
    assert "classes7.dex" in a.namelist()
    for i in a.infolist():
        if sign_meta(i.filename):continue
        contents=(dex.read_bytes() if i.filename=="classes7.dex" else patch_manifest(a.read(i)) if i.filename=="AndroidManifest.xml" else a.read(i))
        b.writestr(i,contents)
    for f in files:b.write(f,"assets/modules/notebook/"+f.name,compress_type=zipfile.ZIP_STORED)
    b.writestr("assets/modules/notebook/parts.tsv",inventory)
with zipfile.ZipFile(src) as a,zipfile.ZipFile(output) as b:
    old={n for n in a.namelist() if not sign_meta(n)}
    changed=[n for n in sorted(old) if a.read(n)!=b.read(n)]
    assert changed==["AndroidManifest.xml","classes7.dex"],changed
    added=sorted(set(b.namelist())-old)
    assert len(added)==4 and all(n.startswith("assets/modules/notebook/") for n in added)
    assert b.testzip() is None
    report={"changed":changed,"unchanged":len(old)-2,"added":added,"parts":inventory,"host_resources_sha256":hashlib.sha256(b.read("resources.arsc")).hexdigest()}
    evidence.write_text(json.dumps(report,indent=2));print(report)
