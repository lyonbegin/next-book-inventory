from androguard.core.dex import DEX, Operand
from androguard.core.analysis.analysis import MethodAnalysis
from loguru import logger
from collections import Counter
from pathlib import Path
import zipfile, gc, json, argparse
logger.remove()
parser = argparse.ArgumentParser(description='Read-only DEX control-flow coverage audit')
parser.add_argument('apk', type=Path)
parser.add_argument('--output', type=Path, default=Path('androguard_cfg_result.json'))
args = parser.parse_args()
prefixes={'account':'Lcom/bytedance/edu/tutor/account/','login':'Lcom/bytedance/edu/tutor/login/','registration_models':'Lhippo/api/turing/user_register/kotlin/'}
summary={k:Counter() for k in prefixes}
all_counts=Counter(); errors=[]
with zipfile.ZipFile(args.apk) as z:
 for n in sorted(i for i in z.namelist() if i.endswith('.dex')):
  dx=DEX(z.read(n)); classes=dx.get_classes();all_counts['dex']+=1;all_counts['classes']+=len(classes)
  for cls in classes:
   ms=cls.get_methods();all_counts['methods']+=len(ms);all_counts['fields']+=len(cls.get_fields())
   key=next((k for k,p in prefixes.items() if cls.get_name().startswith(p)),None)
   if key is None: continue
   s=summary[key];s['classes']+=1;s['methods']+=len(ms);s['fields']+=len(cls.get_fields())
   for m in ms:
    if m.get_code() is None: continue
    s['code_methods']+=1;s['register_slots']+=m.get_code().get_registers_size()
    try:
     ma=MethodAnalysis(dx,m);blocks=list(ma.get_basic_blocks().gets());s['cfg_methods']+=1;s['basic_blocks']+=len(blocks);s['cfg_edges']+=sum(len(b.get_next()) for b in blocks)
    except Exception as e:
     s['cfg_errors']+=1;errors.append([n,cls.get_name(),m.get_name(),type(e).__name__]);continue
    for ins in m.get_instructions():
     name=ins.get_name();s['instructions']+=1
     if name.startswith('invoke-'):s['invokes']+=1
     if name.startswith(('iget','iput','sget','sput')):s['field_accesses']+=1
     if name.startswith('if-'):s['conditional_branches']+=1
     try:s['register_operand_mentions']+=sum(o[0]==Operand.REGISTER for o in ins.get_operands())
     except Exception:s['operand_decode_errors']+=1
  print(n,len(classes),flush=True);del dx,classes;gc.collect()
report={'tool':'Androguard 4.1.3','scope':dict(all_counts),'groups':{k:dict(v) for k,v in summary.items()},'cfg_errors':errors,'limits':'Basic blocks/control-flow and register-operand counts; not a complete interprocedural alias, taint, or runtime analysis.'}
args.output.write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
