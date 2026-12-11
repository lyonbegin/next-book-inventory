"""Compare resource blocks emitted by genuine AAPT2; normalise only mapped references and paths."""
from pathlib import Path
import re,json,sys
p=Path(sys.argv[1])
def blocks(f):
 d={};r=None
 for line in f.read_text().splitlines():
  m=re.match(r'\s*resource\s+(0x[0-9a-fA-F]{8})\b',line)
  if m:r=int(m[1],16);d[r]=[line.strip()]
  elif r is not None:
   if line.startswith('  type ') or line.startswith('Package '):r=None
   elif line.strip():d[r].append(line.strip())
 return d
e,s,u=[blocks(p/f'{n}-resource-dump.txt') for n in ('ebook','store','unified')]
m={int(k,16):int(v,16) for k,v in json.loads((p/'id-map.json').read_text()).items()}
known={v[0].split()[2] for v in s.values()}
def norm(x):
 parts=re.split(r'("(?:\\.|[^"\\])*")',' '.join(x))
 for i in range(0,len(parts),2):
  t=parts[i]
  t=re.sub(r'(?<![\w.:/])([\w.]+/)([\w.$]+)(?=\s|\(|,|\]|$)',lambda g:g[1]+'ks_store_'+g[2] if g[1]+g[2] in known else g[0],t)
  t=re.sub(r'(?<![\w./])([\w.$]+)(\s*\()(0x[0-9a-fA-F]{8})(\))',lambda g:'ks_store_'+g[1]+g[2]+g[3]+g[4] if int(g[3],16) in m else g[0],t)
  t=re.sub(r'0x[0-9a-fA-F]{8}',lambda g:hex(m[int(g[0],16)]) if int(g[0],16) in m else g[0],t)
  t=re.sub(r'(res/[^\s)]+/)([^/\s)]+)',r'\1ks_store_\2',t)
  parts[i]=re.sub(r'\s+',' ',t)
 return ''.join(parts)
def whitespace(x):
 parts=re.split(r'("(?:\\.|[^"\\])*")',' '.join(x))
 for i in range(0,len(parts),2):parts[i]=re.sub(r'\s+',' ',parts[i])
 return ''.join(parts)
ebook_diff=[hex(k) for k,v in e.items() if v!=u.get(k)]
store_diff=[hex(k) for k,v in s.items() if norm(v)!=whitespace(u[m[k]])]
r={'apk_sha256':'635f10fe8bc30d673fc9acd49fded52f37c8158aef10425513b2776f2527c604','build_evidence_artifact':16481335252,'ebook_total':len(e),'ebook_exact_aapt2_blocks':len(e)-len(ebook_diff),'ebook_differences':ebook_diff,'store_total':len(s),'store_normalized_aapt2_blocks':len(s)-len(store_diff),'store_differences':store_diff}
print(json.dumps(r,indent=2));assert not ebook_diff and not store_diff
