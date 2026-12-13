#!/usr/bin/env python3
"""Register and load Notebook's own required internal audio service."""
import sys,re
from pathlib import Path
mode=sys.argv[1];p=Path(sys.argv[2]);s=p.read_text()
if mode=="service":
    assert ".super Ldkc;" in s
    assert not re.search(r"(?m)^\.method .*attachBaseContext\(",s)
    s+="""
.method protected attachBaseContext(Landroid/content/Context;)V
    .locals 0
    invoke-static {p1}, Lkr/reader/unified/NotebookRuntime;->wrap(Landroid/content/Context;)Landroid/content/Context;
    move-result-object p1
    invoke-super {p0, p1}, Ldkc;->attachBaseContext(Landroid/content/Context;)V
    return-void
.end method
"""
elif mode=="factory":
    old="return StoreComponentRegistry.service(n)?"
    assert s.count(old)==1
    s=s.replace(old,'if(NotebookRuntime.isNotebook() && n.equals("com.ryanheise.audioservice.AudioService"))return super.instantiateService(NotebookRuntime.prepare(),n,i);'+old)
elif mode=="manifest":
    marker='    insert=next(i for i,t,tag,a in hn if t==0x103 and tag=="application")'
    assert marker in s
    extra="""
    audio_name="com.ryanheise.audioservice.AudioService"
    assert not any(a.get("name")==audio_name for _,_,_,a in hn)
    service_tag=idx("service")
    audio_attrs=[]
    for attr,rid,kind,value in [
        ("name",0x01010003,3,audio_name),
        ("exported",0x01010010,18,0),
        ("process",0x01010011,3,":notebook"),
        ("foregroundServiceType",0x01010599,17,2),
    ]:
        ai=idx(attr,rid);v=idx(value) if kind==3 else value
        audio_attrs.append((rid,struct.pack("<IIIHBBI",ns,ai,v if kind==3 else NIL,8,0,kind,v)))
    audio_payload=b"".join(x[1] for x in sorted(audio_attrs))
    audio_start=struct.pack("<HHI",0x102,16,36+len(audio_payload))+struct.pack("<IIIIHHHHHH",0,NIL,NIL,service_tag,20,20,len(audio_attrs),0,0,0)+audio_payload
    audio_end=struct.pack("<HHIIIII",0x103,16,24,0,NIL,NIL,service_tag)
"""
    s=s.replace(marker,extra+marker)
    assert "out.extend([start,end]+meta)" in s
    s=s.replace("out.extend([start,end]+meta)","out.extend([start,end]+meta+[audio_start,audio_end])")
    old="    assert new[:j]+new[j+8:]==orig"
    assert old in s
    s=s.replace(old,"    assert new[j+8][2]=={'name':audio_name,'exported':(18,0),'process':':notebook','foregroundServiceType':(17,2)}\n    assert new[:j]+new[j+10:]==orig")
else:raise ValueError(mode)
p.write_text(s)
print("NOTEBOOK_AUDIO_SERVICE_ROUTED",mode)
