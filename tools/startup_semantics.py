#!/usr/bin/env python3
"""Read-only, evidence-oriented method contracts from real Smali; never rewrites APKs.
Dynamic dispatch, async completion, reflective targets and native semantics remain open.
"""
import argparse,collections,csv,hashlib,json,pathlib,re,struct,zipfile
import startup_graph as base

METHOD=re.compile(r'^\.method[ \t]+([^\n]+)\n(.*?)^\.end method',re.M|re.S)
CLASS=re.compile(r'^\.class[ \t]+(?:[^\n]*?[ \t])?(L[^;]+;)[ \t]*$',re.M)
REG=re.compile(r'\b[vp]\d+\b')
CALL=re.compile(r'^invoke-[\w/-]+\s+\{([^}]*)\},\s*(\[*(?:L[^;]+;|[ZBSCIJFD]))->([^\s,]+)')
FIELD=re.compile(r'(L[^;]+;)->([^\s,]+:[^\s,]+)')
LABEL=re.compile(r'^:[\w.$-]+')
TYPE=re.compile(r'\[*(?:L[^;]+;|[VZBSCIJFD])')
ASYNC=re.compile(r'(?i)(Executor;->|Handler;->post|Thread;->start|Coroutine|invokeSuspend|Task;->addOn|enqueue\(|subscribe\(|launch\(|AsyncTask|Future;->|Continuation)')
DYNAMIC=re.compile(r'(Ljava/lang/reflect/|Ljava/lang/Class;->forName|ClassLoader;->loadClass|invoke-custom|invoke-polymorphic)')
UI=re.compile(r'(Landroid/app/Activity;->|Landroid/view/|Landroid/widget/|Landroidx/fragment/|setContentView|startActivity|navigate\()')
NATIVE=re.compile(r'(Ljava/lang/System;->load|Ljava/lang/Runtime;->load)')
PREF=re.compile(r'(SharedPreferences|SQLite|RoomDatabase|DataStore|FileOutputStream)')
CATCH=re.compile(r'^\.catch(?:all|\s+[^ ]+)\s+\{(:[^ ]+)\s+\.\.\s+(:[^ ]+)\}\s+(:\S+)')
def contract(name, body, header):
    args=name.split('(',1)[1].split(')',1)[0] if '(' in name else ''
    ret=name.rsplit(')',1)[-1]
    instructions=[];labels={};pending=[];payload={};payload_lines=[];current=None;catch=[]
    modes=None; register_decl=None; annotation_depth=0
    for line in body.splitlines():
        s=line.strip()
        if not s or s.startswith('#'):continue
        if s.startswith(('.annotation ','.subannotation ')) or (annotation_depth and '= .subannotation ' in s):
            annotation_depth+=1;continue
        if annotation_depth:
            if s.startswith(('.end annotation','.end subannotation')):annotation_depth-=1
            continue
        if s.startswith(('.locals ','.registers ')):register_decl=s;continue
        if s.startswith('.catch'):
            m=CATCH.search(s)
            if m:catch.append(m.groups())
            continue
        if modes:
            if s.startswith('.end '):
                if current:payload[current]=payload_lines
                modes=None;current=None;payload_lines=[];pending=[]
            else:
                if modes!='.array-data':
                    matches=re.findall(r':[\w.$-]+',s)
                    payload_lines.extend(matches)
            continue
        if s.startswith(('.packed-switch','.sparse-switch','.array-data')):
            modes=s.split()[0];current=pending[-1] if pending else None;pending=[];continue
        if s.startswith(':'):pending.append(s.split()[0]);continue
        if s.startswith('.'):continue
        for l in pending:labels[l]=len(instructions)
        pending=[]
        op=s.split()[0]
        # Only redact all literal string contents, never export them.
        if op.startswith('const-string'):s=s.split(',',1)[0]+', <redacted>'
        instructions.append((op,s))
    for l in pending:labels[l]=len(instructions)
    calls=[];fields=[];edges=[];returns=[];writes=[];reads=[];unknown=[];flags=set();exceptions=[]
    n=len(instructions)
    for i,(op,s) in enumerate(instructions):
        argsreg=REG.findall(s.split(',',1)[0] if op.startswith('const-string') else s.split('->',1)[0])
        if m:=CALL.match(s):
            reg=REG.findall(m[1]);target=m[2]+'->'+m[3]
            calls.append({'index':i,'kind':op,'target':target,'registers':reg,'range':'..' in m[1]})
            reads.extend((i,r,'invoke') for r in reg)
            if ASYNC.search(target):flags.add('async_boundary')
            if DYNAMIC.search(target):flags.add('dynamic_dispatch')
            if UI.search(target):flags.add('ui_reference')
            if NATIVE.search(target):flags.add('native_load')
            if PREF.search(target):flags.add('persistence_reference')
        elif op.startswith(('invoke-custom','invoke-polymorphic')):
            flags.add('dynamic_dispatch');unknown.append((i,op))
        elif op.startswith(('iget','iput','sget','sput')):
            m=FIELD.search(s);kind='read' if op.startswith(('iget','sget')) else 'write'
            fields.append({'index':i,'kind':kind,'field':m[1]+'->'+m[2] if m else '<unresolved>','registers':argsreg})
            if kind=='read' and argsreg:
                writes.append((i,argsreg[0],op));reads.extend((i,r,op) for r in argsreg[1:])
            else:reads.extend((i,r,op) for r in argsreg)
        elif op.startswith(('move-result','move-exception','const','new-instance','new-array','move','array-length','instance-of','aget','cmp','neg-','not-')) or re.match(r'^(add|sub|mul|div|rem|and|or|xor|shl|shr|ushr|rsub|int-to|long-to|float-to|double-to)-',op):
            if argsreg:
                writes.append((i,argsreg[0],op));reads.extend((i,r,op) for r in argsreg[1:])
                if '/2addr' in op:reads.append((i,argsreg[0],op))
        elif op.startswith(('return','throw','if-','aput','monitor-','packed-switch','sparse-switch','fill-array-data','filled-new-array','check-cast')):
            reads.extend((i,r,op) for r in argsreg)
            if op.startswith('return'):returns.append({'index':i,'opcode':op,'registers':argsreg})
            if op=='throw':flags.add('throws')
        elif op in ('nop',) or op.startswith('goto'):pass
        else:unknown.append((i,op))
        # Instruction-level normal CFG; exception intervals kept separately.
        branch=re.findall(r':[\w.$-]+',s)
        if op.startswith(('goto','if-')) and branch:
            t=labels.get(branch[-1])
            if t is not None and t<n:edges.append((i,t,'branch'))
            else:flags.add('unresolved_branch_label')
        if op in ('packed-switch','sparse-switch') and branch:
            if branch[-1] not in payload:flags.add('unresolved_switch_payload')
            for lab in payload.get(branch[-1],[]):
                t=labels.get(lab)
                if t is not None and t<n:edges.append((i,t,'switch'))
                else:flags.add('unresolved_switch_target')
        if not op.startswith(('goto','return','throw')) and i+1<n:edges.append((i,i+1,'fallthrough'))
    for start,end,handler in catch:
        if all(t in labels for t in (start,end,handler)):
            exceptions.append([labels[start],labels[end],labels[handler]])
        else:flags.add('unresolved_exception_label')
    if 'native' in header.split():flags.add('native_body_unavailable')
    if 'abstract' in header.split():flags.add('abstract_body_unavailable')
    if 'suspend' in name.lower() or 'Continuation;' in name:flags.add('async_boundary')
    if unknown:flags.add('unclassified_register_op')
    # Def-use is conservative index-level evidence, not an SSA/dataflow proof.
    return {'method':name,'parameter_types':TYPE.findall(args),'return_type':ret,'register_declaration':register_decl,'instruction_count':n,'opcode_sha256':hashlib.sha256('\n'.join(op for op,_ in instructions).encode()).hexdigest(),'calls':calls,'fields':fields,'return_sites':returns,'register_reads':reads,'register_writes':writes,'unclassified_ops':unknown,'normal_cfg_edges':edges,'try_handler_ranges':exceptions,'flags':sorted(flags),'body_sha256':hashlib.sha256(body.encode()).hexdigest()}

def main():
    p=argparse.ArgumentParser();p.add_argument('--apk',type=pathlib.Path,required=True);p.add_argument('--smali',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    man=base.manifest(a.apk);classes,methods=base.parse(a.smali)
    roots=base.roots(man,classes,methods)
    # Launcher and major main/home Activities: include display and resume callbacks.
    lifecycle=['onCreate(Landroid/os/Bundle;)V','onStart()V','onResume()V','onPostCreate(Landroid/os/Bundle;)V','onPostResume()V','onNewIntent(Landroid/content/Intent;)V','onWindowFocusChanged(Z)V']
    targets={p['target'] or p['class'] for p in man['launchers']}
    targets.update(p['class'] for p in man['components'] if p['kind']=='activity' and (p['class'].endswith(('.MainActivity','.MainV3Activity','.KyoboEbookHubActivity'))))
    for t in sorted(targets):
        for m in lifecycle:
            k=base.descriptor(t)+'->'+m
            roots.append({'kind':'activity_lifecycle','component':t,'requested':k,'resolved':base.resolve(k,classes,methods)})
    dist={};q=collections.deque()
    for r in roots:
        if r['resolved'] and r['resolved'] not in dist:dist[r['resolved']]=0;q.append(r['resolved'])
    while q:
        k=q.popleft()
        for c in methods[k]['calls']:
            t=base.resolve(c,classes,methods)
            if t and t not in dist:dist[t]=dist[k]+1;q.append(t)
    # Record full inventory but export semantic contracts only for reachable startup scope.
    with (a.out/'all-method-inventory.csv').open('w') as f:
        w=csv.writer(f);w.writerow(['method','startup_static_depth','native','abstract'])
        for k,m in sorted(methods.items()):w.writerow([k,dist.get(k,''),m['native'],m['abstract']])
    counts=collections.Counter();seen=set();flagged=[];targets_map={}
    with (a.out/'startup-contracts.jsonl').open('w') as f:
        byclass=collections.defaultdict(set)
        for k in dist:byclass[k.split('->',1)[0]].add(k)
        for c,keys in sorted(byclass.items()):
            file=a.smali/classes[c]['file'];txt=file.read_text(errors='replace')
            for m in METHOD.finditer(txt):
                k=c+'->'+m[1].split()[-1]
                if k not in keys:continue
                r=contract(k,m[2],m[1]);r['depth']=dist[k]
                for call in r['calls']:call['resolved']=base.resolve(call['target'],classes,methods)
                seen.add(k);counts.update(r['flags']);counts['instructions']+=r['instruction_count'];counts['cfg_edges']+=len(r['normal_cfg_edges']);counts['calls']+=len(r['calls']);counts['field_refs']+=len(r['fields'])
                if r['flags']:flagged.append({'method':k,'flags':';'.join(r['flags'])})
                f.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
    assert seen==set(dist),(len(seen),len(dist))
    (a.out/'roots.json').write_text(json.dumps(roots,indent=2))
    (a.out/'analysis-summary.json').write_text(json.dumps({'package':man['package'],'classes':len(classes),'all_defined_methods':len(methods),'static_startup_contracts':len(seen),'activity_targets':sorted(targets),'counts':dict(counts),'limitations':'Static normal CFG and exception intervals; register access indexes not SSA, indirect dispatch/async/native completion not verified; no runtime or semantic completion claim.'},indent=2))
    with (a.out/'review-queue.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=['method','flags']);w.writeheader();w.writerows(flagged)
    print((a.out/'analysis-summary.json').read_text())
if __name__=='__main__':main()
