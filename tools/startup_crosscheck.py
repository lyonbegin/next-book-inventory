#!/usr/bin/env python3
"""Independent Androguard DEX checks and JADX output coverage; structural metadata only."""
import argparse,collections,csv,json,pathlib,re,zipfile
from androguard.core.dex import DEX
from loguru import logger
logger.remove()
p=argparse.ArgumentParser();p.add_argument('--apk',type=pathlib.Path,required=True);p.add_argument('--report',type=pathlib.Path,required=True);p.add_argument('--jadx',type=pathlib.Path,required=True);a=p.parse_args()
contracts={r['method']:r for r in map(json.loads,(a.report/'startup-contracts.jsonl').open())}
inventory={r['method'] for r in csv.DictReader((a.report/'all-method-inventory.csv').open())}
seen=set();selected=set();mismatch=[];count=collections.Counter()
with zipfile.ZipFile(a.apk) as z:
    for n in z.namelist():
        if not re.fullmatch(r'classes\d*\.dex',n):continue
        dex=DEX(z.read(n))
        for c in dex.get_classes():
            count['classes']+=1
            for m in c.get_methods():
                k=str(c.get_name())+'->'+str(m.get_name())+str(m.get_descriptor()).replace(' ','')
                seen.add(k)
                if k not in contracts:continue
                selected.add(k);r=contracts[k]
                # Compare independent DEX-decoded counts excluding payload pseudo-instructions.
                instructions=[i for i in m.get_instructions() if 'payload' not in i.get_name()]
                invokes=sum(i.get_name().startswith('invoke-') and not i.get_name().startswith(('invoke-custom','invoke-polymorphic')) for i in instructions)
                fields=sum(i.get_name().startswith(('iget','iput','sget','sput')) for i in instructions)
                for key,b,v in [('instructions',len(instructions),r['instruction_count']),('invokes',invokes,len(r['calls'])),('fields',fields,len(r['fields']))]:
                    if b!=v:mismatch.append({'method':k,'metric':key,'androguard':b,'baksmali':v})
        del dex
java=list(a.jadx.rglob('*.java')); errors=0
for f in java:
    if 'JADX ERROR' in f.read_text(errors='replace') or 'Method not decompiled:' in f.read_text(errors='replace'):errors+=1
out={'androguard_classes':count['classes'],'androguard_methods':len(seen),'baksmali_methods':len(inventory),'method_identity_missing_in_androguard':len(inventory-seen),'method_identity_missing_in_baksmali':len(seen-inventory),'startup_contracts':len(contracts),'startup_contracts_found_in_androguard':len(selected),'count_mismatches':len(mismatch),'jadx_java_files':len(java),'jadx_files_with_error_markers':errors,'limitations':'Count agreement is not behavioral or semantic equivalence. No source text included.'}
(a.report/'crosscheck-summary.json').write_text(json.dumps(out,indent=2));(a.report/'crosscheck-mismatches.json').write_text(json.dumps(mismatch,indent=2));print(json.dumps(out,indent=2))
