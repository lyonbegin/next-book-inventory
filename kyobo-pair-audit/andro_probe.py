import sys,json,zipfile,re,collections
from loguru import logger
logger.remove()
from androguard.core.dex import DEX
from androguard.core.apk import APK
apk=sys.argv[1]; out=sys.argv[2]
counts=collections.Counter(); db=[]; links=collections.Counter(); link_examples={}; classes=set(); modules=collections.Counter()
with zipfile.ZipFile(apk) as z:
    for n in z.namelist():
        if not re.fullmatch(r'classes\d*\.dex',n):continue
        dex=DEX(z.read(n)); part='store' if n in ('classes.dex','classes2.dex') else 'factory' if n=='classes9.dex' else 'ebook'
        for c in dex.get_classes():
            owner=c.get_name();classes.add(owner); modules[part]+=1
            for m in c.get_methods():
                counts['methods']+=1
                if not m.get_code():continue
                relevant=bool(re.search(r'/(?:androidx/(?:room|work|sqlite)/|kotlin/)',owner))
                # WorkManager DB names and SQL schema strings, independently decoded from DEX instructions.
                for ins in m.get_instructions():
                    op=ins.get_name()
                    if not (op.startswith('const-string') or relevant and op.startswith('invoke')):continue
                    val=ins.get_output()
                    if op.startswith('const-string') and re.search(r'androidx\.work\.workdb|CREATE (?:UNIQUE )?(?:TABLE|INDEX).*Dependency|DROP INDEX.*Dependency|PRAGMA (?:index|foreign_key|table_info)',val,re.I):
                        if len(db)<160:db.append({'dex':n,'module':part,'class':owner,'method':m.get_name(),'value':val[:400]})
                    if relevant and op.startswith('invoke') and part=='ebook':
                        for pkg in ('androidx/room/','androidx/sqlite/','androidx/work/','kotlin/'):
                            if re.search(r'L'+pkg,val):
                                k='ebook_to_unprefixed_'+pkg; links[k]+=1
                                if len(link_examples.setdefault(k,[]))<10:link_examples[k].append({'caller':owner,'method':m.get_name(),'call':val[:250]})
        del dex
a=APK(apk)
report={'class_count':len(classes),'module_class_counts':dict(modules),'method_definitions':counts['methods'],'db_evidence':db,'ebook_unprefixed_calls':dict(links),'examples':link_examples,'manifest_activity_count':len(a.get_activities()),'manifest_services':len(a.get_services()),'manifest_receivers':len(a.get_receivers()),'manifest_providers':len(a.get_providers()),'scope':'all DEX definitions; selected database strings and instruction-level calls; not full call graph'}
open(out,'w').write(json.dumps(report,indent=2))
