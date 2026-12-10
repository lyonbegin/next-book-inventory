import pathlib,re,json,sys
root=pathlib.Path(sys.argv[1]); target=pathlib.Path(sys.argv[2])
base='testebook/com/kyobo/ebook/common/b2c'
helper='Ltestebook/diag/ShelfTrace;'
# Only read-oriented bookshelf synchronization and data presentation code.
rules={
 'repository/sync/SyncBookRepositoryImpl':{'a','b','r'},
 'database/room/bookv1/dao/sync/RequestBookshelfAndBooksFinally':{'A','i','k','l','p','q','r','s','t','u','v','x','z'},
 'repository/bookshelfs/BookshelfRepositoryImpl':{'a','f'},
 'api/response/ResSync':{'d'},
 'api/response/ResMyRoom':{'d'},
 'api/response/ResEbooksAll':{'d'},
 'api/response/ResBookshelfInfo':{'d'},
 'api/response/ResSyncResultData':{'a','b','c'},
 'api/response/ResEbooksAllData':{'a','b'},
}
for r in ['ui/mainV3/compose/viewmodel/AppViewModelImpl$startSync$1','ui/mainV3/compose/viewmodel/AppViewModelImpl$startSync$1$1','ui/mainV3/compose/viewmodel/AppViewModelImpl$loginCompleteBookshelfFlow$1$1','repository/sync/SyncBookRepositoryImpl$syncBookStart$5','database/room/bookv1/dao/sync/RequestBookshelfAndBooksFinally$requestHiddenAndBookshelfAndBooks$1','database/room/bookv1/dao/sync/RequestBookshelfAndBooksFinally$startRequest$1']:
 rules[r]={'invokeSuspend'}
# Include Room methods that read/synchronize books, not generic data access unrelated to this flow.
for rel in ['database/room/bookv1/dao/sync/SyncBookDao_Impl','database/room/bookv1/dao/BooksDao_Impl']:
 p=root/(base+'/'+rel+'.smali')
 if p.exists():
  names=set(re.findall(r'^\.method[^\n]*? ([^ (]+)\(',p.read_text(),re.M))
  rules[rel]={n for n in names if re.search(r'(?i)(updateBooksAndBookshelf|basicBookshelf|defaultBookshelf|getBookshelf|syncBooks|syncBook|bookCount|booksCount)',n)}
def toks(s):return re.findall(r'\[*L[^;]+;|\[*[ZBSCIJFD]',s)
def obj(t):return t.startswith(('L','['))
def width(t):return 2 if t in ('J','D') else 1
def esc(s):return s.replace('\\','\\\\').replace('"','\\"')
def call(reg,t,m):
 if t=='V':return f'    invoke-static {{}}, {helper}->{m}()V'
 n=int(reg[1:]); end=reg[0]+str(n+width(t)-1)
 return f'    invoke-static/range {{{reg} .. {end}}}, {helper}->{m}({t})V'
def emit_const(msg):
 return f'    const-string v0, "{esc(msg)}"\n    invoke-static {{v0}}, {helper}->mark(Ljava/lang/String;)V\n'
def emit_arg(msg,t,reg):
 if obj(t):
  return f'    const-string v0, "{esc(msg)}"\n    invoke-static {{{{v0, {reg}}}}}, {helper}->value(Ljava/lang/String;Ljava/lang/Object;)V\n'.replace('{{','{').replace('}}','}')
 if t=='Z':
  return f'    const-string v0, "{esc(msg)}"\n    invoke-static {{{{v0, {reg}}}}}, {helper}->flag(Ljava/lang/String;Z)V\n'.replace('{{','{').replace('}}','}')
 return emit_const(msg+' primitive='+t)
helpers=[]; inventory=[]
def make_helper(n,event,key,args):
 sig=''.join(args);count=sum(width(x) for x in args)
 out=f'.method public static {n}({sig})V\n    .locals 1\n    :begin_{n}\n'+emit_const(key+' '+event)
 idx=0
 for i,t in enumerate(args):
  out+=emit_arg(key+' '+event+' arg'+str(i),t,'p'+str(idx));idx+=width(t)
 out+=f'    :end_{n}\n    return-void\n    .catch Ljava/lang/Throwable; {{:begin_{n} .. :end_{n}}} :catch_{n}\n    :catch_{n}\n    move-exception v0\n    return-void\n.end method\n'
 helpers.append(out)
def patch_method(m,rel):
 src=m.group(0);hdr=src.splitlines()[0]
 mm=re.search(r' ([^ (]+)\(([^)]*)\)(\S+)$',hdr)
 if not mm:return src
 name,ps,ret=mm.groups()
 if name not in rules[rel] or any(x in hdr.split() for x in ('abstract','native','constructor')):return src
 args=toks(ps)
 if ''.join(args)!=ps:return src
 static=' static ' in hdr
 # Entry logger accepts only the original explicit parameters (no implicit this).
 # Parameter registers are contiguous; the original method register allocation is untouched.
 num=len(inventory);key=rel.rsplit('/',1)[-1]+'.'+name+'#'+str(num)
 if sum(width(t) for t in args)>10: return src # 35c limit for helper's internal v0,pN
 e='e'+str(num);o='o'+str(num);x='x'+str(num)
 make_helper(e,'ENTER',key,args)
 make_helper(o,'RETURN',key,[] if ret=='V' else [ret])
 make_helper(x,'EXCEPTION',key,['Ljava/lang/Throwable;'])
 lines=src.splitlines()
 entry=0;ann=0
 for i,line in enumerate(lines[1:],1):
  s=line.strip()
  if s.startswith(('.annotation','.subannotation')):ann+=1
  if s.startswith(('.end annotation','.end subannotation')):ann-=1;continue
  if ann or not s or s.startswith(('.','#')):continue
  entry=i;break
 if not entry:raise RuntimeError('no entry: '+key)
 if args:
  p=0 if static else 1; last=p+sum(width(t) for t in args)-1
  start=f'    invoke-static/range {{p{p} .. p{last}}}, {helper}->{e}({ps})V'
 else:start=f'    invoke-static {{}}, {helper}->{e}()V'
 changes={'entry':1,'return':0,'exceptions':0,'http_response_cast':0}
 out=[]
 for i,line in enumerate(lines):
  if i==entry:out.append(start)
  s=line.strip()
  match=re.fullmatch(r'return(?:-object|-wide)? ([vp]\d+)',s)
  if s=='return-void':
   out.append(call('v0','V',o));changes['return']+=1
  elif match:
   out.append(call(match[1],ret,o));changes['return']+=1
  elif re.fullmatch(r'throw [vp]\d+',s):
   out.append(call(s.split()[1],'Ljava/lang/Throwable;',x));changes['exceptions']+=1
  out.append(line)
  if re.fullmatch(r'move-exception [vp]\d+',s):
   out.append(call(s.split()[1],'Ljava/lang/Throwable;',x));changes['exceptions']+=1
  # The resumed coroutine's Retrofit response is available after its checked cast.
  cast=re.fullmatch(r'check-cast ([vp]\d+), L(?:testebook/)?retrofit2/x;',s)
  if cast:
   nm='h'+str(num)
   if changes['http_response_cast']==0:make_helper(nm,'HTTP_RESPONSE',key,['Ljava/lang/Object;'])
   out.append(call(cast[1],'Ljava/lang/Object;',nm));changes['http_response_cast']+=1
 inventory.append({'id':num,'method':key,'descriptor':ps+'->'+ret,**changes})
 return '\n'.join(out)
for rel in rules:
 p=root/(base+'/'+rel+'.smali')
 if p.exists():
  s=p.read_text()
  t=re.sub(r'(?ms)^\.method [^\n]*\n.*?^\.end method',lambda m:patch_method(m,rel),s)
  if t!=s:p.write_text(t)
assert len(inventory)>=15,len(inventory)
assert len(helpers)<380,len(helpers)
p=root/'testebook/diag/ShelfTrace.smali';p.parent.mkdir(parents=True,exist_ok=True)
p.write_text('''.class public final Ltestebook/diag/ShelfTrace;
.super Ljava/lang/Object;
.method public static mark(Ljava/lang/String;)V
    .locals 1
    const-string v0, "ShelfTrace"
    invoke-static {v0,p0}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I
    return-void
.end method
.method public static flag(Ljava/lang/String;Z)V
    .locals 2
    invoke-static {p1}, Ljava/lang/String;->valueOf(Z)Ljava/lang/String;
    move-result-object v0
    const-string v1, " bool="
    invoke-virtual {p0,v1}, Ljava/lang/String;->concat(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    invoke-virtual {v1,v0}, Ljava/lang/String;->concat(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Ltestebook/diag/ShelfTrace;->mark(Ljava/lang/String;)V
    return-void
.end method
.method public static value(Ljava/lang/String;Ljava/lang/Object;)V
    .locals 5
    if-nez p1, :non_null
    const-string v0, " null"
    goto :emit
    :non_null
    invoke-virtual {p1}, Ljava/lang/Object;->getClass()Ljava/lang/Class;
    move-result-object v0
    invoke-virtual {v0}, Ljava/lang/Class;->getName()Ljava/lang/String;
    move-result-object v0
    instance-of v1,p1,Ljava/util/Collection;
    if-eqz v1,:map
    move-object v2,p1
    check-cast v2,Ljava/util/Collection;
    invoke-interface {v2}, Ljava/util/Collection;->size()I
    move-result v1
    goto :size
    :map
    instance-of v1,p1,Ljava/util/Map;
    if-eqz v1,:response
    move-object v2,p1
    check-cast v2,Ljava/util/Map;
    invoke-interface {v2}, Ljava/util/Map;->size()I
    move-result v1
    :size
    invoke-static {v1}, Ljava/lang/String;->valueOf(I)Ljava/lang/String;
    move-result-object v1
    const-string v2, " size="
    invoke-virtual {v0,v2}, Ljava/lang/String;->concat(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    invoke-virtual {v0,v1}, Ljava/lang/String;->concat(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    goto :emit
    :response
    instance-of v1,p1,Ltestebook/retrofit2/x;
    if-eqz v1,:emit
    move-object v2,p1
    check-cast v2,Ltestebook/retrofit2/x;
    invoke-virtual {v2}, Ltestebook/retrofit2/x;->b()I
    move-result v1
    invoke-static {v1}, Ljava/lang/String;->valueOf(I)Ljava/lang/String;
    move-result-object v1
    const-string v2, " HTTP_STATUS="
    invoke-virtual {v0,v2}, Ljava/lang/String;->concat(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    invoke-virtual {v0,v1}, Ljava/lang/String;->concat(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    :emit
    const-string v3, " type="
    invoke-virtual {p0,v3}, Ljava/lang/String;->concat(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v3
    invoke-virtual {v3,v0}, Ljava/lang/String;->concat(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Ltestebook/diag/ShelfTrace;->mark(Ljava/lang/String;)V
    return-void
.end method
'''+'\n'.join(helpers))
target.write_text(json.dumps(inventory,ensure_ascii=False,indent=2))
print('instrumented',len(inventory),'methods; entry/return/exception',sum(i['entry'] for i in inventory),sum(i['return'] for i in inventory),sum(i['exceptions'] for i in inventory))
