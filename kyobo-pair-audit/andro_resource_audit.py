"""Read-only inventory using Androguard's official DEX, APK and ARSC parsers."""
import collections, json, pathlib, re, sys, zipfile
from loguru import logger
logger.remove()
from androguard.core.dex import DEX
from androguard.core.apk import APK
root=pathlib.Path(sys.argv[1]); out=pathlib.Path(sys.argv[2])
for role in ("outer","store","store-input","ebook-input"):
    path=root/(role+".apk")
    apk=APK(str(path)); arsc=apk.get_android_resources()
    packages=arsc.get_packages_names()
    table={}
    for package in packages:
        # Public resource XML is decoded by Androguard itself.
        table[package]=arsc.get_public_resources(package).decode(errors="replace")
        (out/f"{role}-{package}-public.xml").write_text(table[package])
    calls=[]; methods=0; dex_files=[]; classes=set(); definition_counts=collections.Counter()
    known={"Ltestmungo/ib/e6;","Ltestmungo/u/i;","Ltestmungo/vl/o;","Lkr/reader/unified/ModuleContext;","Lkr/reader/unified/ModuleResources;","Lkr/reader/unified/StartupTrialBridge;"}
    direct=[]
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if not re.fullmatch(r"classes\d*\.dex",name):continue
            dex_files.append(name)
            dex=DEX(z.read(name))
            for cls in dex.get_classes():
                owner=cls.get_name();classes.add(owner)
                for m in cls.get_methods():
                    methods+=1
                    if not m.get_code():continue
                    ins=list(m.get_instructions())
                    lines=[f"{x.get_name()} {x.get_output()}" for x in ins]
                    for i,x in enumerate(ins):
                        if x.get_name().startswith("invoke") and ("Landroid/content/res/Resources;->getIdentifier" in lines[i] or "Landroid/content/res/Resources;->getResourcePackageName" in lines[i]):
                            calls.append({"dex":name,"class":owner,"method":m.get_name(),"descriptor":m.get_descriptor(),"instruction":lines[i],"before":lines[max(i-20,0):i],"after":lines[i+1:i+7]})
                    if owner in known:
                        direct.append({"dex":name,"class":owner,"method":m.get_name(),"descriptor":m.get_descriptor(),"instructions":lines})
            del dex
    result={"apk":role,"package":apk.get_package(),"resource_packages":packages,"dex_files":dex_files,"class_count":len(classes),"methods":methods,"resource_name_lookup_count":len(calls),"calls":calls,"target_methods":direct}
    (out/(role+"-androguard.json")).write_text(json.dumps(result,indent=2))
    print(role,apk.get_package(),packages,"DEX",len(dex_files),"methods",methods,"resource name calls",len(calls),flush=True)
