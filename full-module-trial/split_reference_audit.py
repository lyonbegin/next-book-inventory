"""Read-only reference closure audit for an installed split APK set.
No APK is modified or copied into the repository.
Usage: python split_reference_audit.py base.apk split1.apk split2.apk ...
"""
import sys, zipfile, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unified-resource-trial"))
from merge_pool import Table, U16, U32

def refs(table):
    for (typ, conf), (_, vals) in table.config.items():
        for i,v in vals.items():
            source=0x7f000000 | typ<<16 | i
            def typed(p):
                return U32(v,p+4) if v[p+3] in (1,2,7,8) else None
            if U16(v,2)&1:
                values=[U32(v,8)]
                for j in range(U32(v,12)):
                    p=U16(v,0)+12*j
                    values.extend([U32(v,p),typed(p+4)])
            else:
                values=[typed(U16(v,0))]
            for rid in values:
                if rid is not None and rid>>24==0x7f:
                    yield source,rid

def audit(paths):
    tables=[]
    for p in paths:
        with zipfile.ZipFile(p) as z:
            if 'resources.arsc' in z.namelist():
                tables.append((str(p),Table(z.read('resources.arsc'))))
    if not tables:
        raise ValueError('No resource tables')
    base=tables[0][1];union=set().union(*(t.entries.keys() for _,t in tables))
    base_missing={r for _,r in refs(base) if r not in base.entries}
    all_refs={r for _,t in tables for _,r in refs(t)}
    return {'unique_resource_ids':len(union),'unique_internal_references':len(all_refs),
            'base_missing':len(base_missing),'unresolved_after_splits':[hex(r) for r in sorted(all_refs-union)],
            'parts':[{'path':p,'ids':len(t.entries),'base_missing_resolved':len(base_missing&t.entries.keys())} for p,t in tables]}
if __name__=='__main__':
    result=audit(sys.argv[1:])
    print(json.dumps(result,indent=2))
    sys.exit(bool(result['unresolved_after_splits']))
