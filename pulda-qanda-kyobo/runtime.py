"""Qanda-host/Pulda module port of the verified Kyobo architecture.
Run only with the hash-pinned private inputs. No authentication or feature-check code is changed.
"""
import argparse,collections,copy,hashlib,io,json,re,struct,subprocess,sys,zipfile
from pathlib import Path
SOURCE=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(SOURCE/'activity-all-trial'))
from manifest_tools import parse,make_pool,U32,NIL
HOST='com.mathpresso.qanda'
MODULE='com.filledu.pulda2'
HOST_APP='com.mathpresso.qanda.app.App'
HOST_MAIN='com.mathpresso.qanda.mainV2.ui.MainActivity'
MODULE_MAIN='com.filledu.pulda2.MainActivity'
BRIDGE='Lkr/reader/unified/StartupTrialBridge;'
COMPONENTS={'activity','activity-alias','service','receiver','provider'}
DISABLED='com.google.android.gms.metadata.ModuleDependencies'
PREFIX='pq_pulda_'
def sig(n):return bool(re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',n,re.I))
def read_apk(apk,n):
 with zipfile.ZipFile(apk) as z:return z.read(n)
def tree(b):
 c,ss,sd,rm,nn=parse(b);stack=[];allnodes=[]
 for pos,t,k,a in nn:
  if t==0x102:
   v={'start':pos,'tag':k,'attrs':a,'children':[],'parent':stack[-1]['tag'] if stack else None}
   if stack:stack[-1]['children'].append(v)
   stack.append(v);allnodes.append(v)
  else:
   v=stack.pop();assert v['tag']==k;v['end']=pos
 assert not stack
 return (c,ss,sd,rm,allnodes)
def canonical(n):
 return (n['tag'],n['attrs'],[canonical(c) for c in n['children']])
def merge_manifest(host,mod,outdir):
 hc,hs,hd,hm,hn=tree(host);mc,ms,md,mm,mn=tree(mod)
 ha=next(n for n in hn if n['tag']=='application');ma=next(n for n in mn if n['tag']=='application')
 hcomp={x['attrs']['name']:x for x in ha['children'] if x['tag'] in COMPONENTS}
 mcomp={x['attrs']['name']:x for x in ma['children'] if x['tag'] in COMPONENTS}
 both=set(hcomp)&set(mcomp);assert len(both)==17,both
 assert canonical(hcomp[DISABLED])==canonical(mcomp[DISABLED])
 renamed={n:'kr.reader.pulda.component.'+n for n in sorted(both-{DISABLED})}
 values={**renamed, MODULE+'.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION':HOST+'.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION',
 MODULE+'.flutter.image_provider':HOST+'.flutter.image_provider',
 MODULE+'.flutter.printing':HOST+'.flutter.printing',
 MODULE+'.firebaseinitprovider':HOST+'.pq.pulda.firebaseinitprovider',
 MODULE+'.androidx-startup':HOST+'.pq.pulda.androidx-startup',
 MODULE+'.flutterfirebasemessaginginitprovider':HOST+'.pq.pulda.flutterfirebasemessaginginitprovider'}
 def add(val,rid=0):
  for j,x in enumerate(hs):
   if x==val and (hm[j] if j<len(hm) else 0)==rid:return j
  i=len(hs);hs.append(val);raw=val.encode('utf-16le');assert len(raw)//2<32768
  hd.append(struct.pack('<H',len(raw)//2)+raw+b'\0\0')
  if rid:hm.extend([0]*(i+1-len(hm)));hm[i]=rid
  return i
 def idx(i,value=False):
  if i==NIL:return i
  val=ms[i];rid=mm[i] if i<len(mm) else 0
  return add(values.get(val,val) if value else val,0 if value else rid)
 def clone(n,remove_launcher=False):
  drop=set()
  if remove_launcher:
   for f in n['children']:
    if f['tag']=='intent-filter':
     if any(x['tag']=='category' and x['attrs'].get('name')=='android.intent.category.LAUNCHER' for x in f['children']):
      assert all(x['tag'] in ('action','category') for x in f['children'])
      drop.update(range(f['start'],f['end']+1))
  result=[]
  for pos in range(n['start'],n['end']+1):
   if pos in drop:continue
   typ,x=mc[pos]
   if typ not in (0x102,0x103):result.append(x);continue
   y=bytearray(x)
   for p in (12,16,20):struct.pack_into('<I',y,p,idx(U32(y,p)))
   if typ==0x102:
    st,stride,count=struct.unpack_from('<HHH',y,24)
    for i in range(count):
     p=16+st+i*stride
     for q in (0,4):struct.pack_into('<I',y,p+q,idx(U32(y,p+q)))
     struct.pack_into('<I',y,p+8,idx(U32(y,p+8),True))
     if y[p+15]==3:struct.pack_into('<I',y,p+16,idx(U32(y,p+16),True))
   result.append(bytes(y))
  return result
 app=[];top=[];shared=[];registry=collections.defaultdict(list)
 host_direct={(x['tag'],x['attrs'].get('name')):x for x in ha['children']}
 for x in ma['children']:
  kind=x['tag'];n=x['attrs'].get('name');key=(kind,n)
  if kind in COMPONENTS:
   if n==DISABLED:shared.append([kind,n,'identical disabled declaration']);continue
   app.extend(clone(x,kind in ('activity','activity-alias')))
   registry[kind].append(renamed.get(n,n))
  elif kind in ('meta-data','property','uses-library','uses-native-library'):
   if key in host_direct:
    shared.append([kind,n,'host declaration kept; module ApplicationInfo metadata is routed independently'])
   else:app.extend(clone(x))
 hroot=next(x for x in hn if x['tag']=='manifest');mroot=next(x for x in mn if x['tag']=='manifest')
 htop={(x['tag'],x['attrs'].get('name')):x for x in hroot['children']}
 insert={}
 for x in mroot['children']:
  kind=x['tag'];a=x['attrs'];n=values.get(a.get('name'),a.get('name'));key=(kind,n)
  if kind in ('uses-permission','uses-permission-sdk-23','permission','uses-feature','supports-screens'):
   if key not in htop:top.extend(clone(x))
   else:shared.append([kind,n,'existing host declaration'])
  elif kind=='queries':
   hq=next((y for y in hroot['children'] if y['tag']=='queries'),None)
   if hq is None:top.extend(clone(x))
   else:
    existing=[canonical(y) for y in hq['children']]
    insert.setdefault(hq['end'],[]).extend(z for y in x['children'] if canonical(y) not in existing for z in clone(y))
 # Preserve host application identity; replace only component factory.
 factory='kr.reader.unified.ModuleActivityFactory'
 ni=add(factory);begin=bytearray(hc[ha['start']][1])
 st,stride,count=struct.unpack_from('<HHH',begin,24);found=0
 for i in range(count):
  p=16+st+i*stride
  if hs[U32(begin,p+4)]=='appComponentFactory':
   struct.pack_into('<I',begin,p+8,ni);struct.pack_into('<I',begin,p+16,ni);found+=1
 assert found==1
 body=[]
 for pos,(t,x) in enumerate(hc):
  body.extend(insert.get(pos,[]))
  if pos==ha['start']:body.extend(top);x=bytes(begin)
  if pos==ha['end']:body.extend(app)
  if t==1:x=make_pool(hd)
  if t==0x180:x=struct.pack('<HHI',0x180,8,8+4*len(hm))+struct.pack('<'+'I'*len(hm),*hm)
  body.append(x)
 b=b''.join(body);out=struct.pack('<HHI',3,8,len(b)+8)+b
 _,_,_,_,after=tree(out)
 a=next(x for x in after if x['tag']=='application')
 assert len([x for x in after if x['tag']=='category' and x['attrs'].get('name')=='android.intent.category.LAUNCHER'])==1
 for n,x in hcomp.items():assert any(canonical(y)==canonical(x) for y in a['children'] if y['tag'] in COMPONENTS)
 for n in registry.values():
  for k in n:assert sum(x['attrs'].get('name')==k for x in a['children'])==1
 report={'renamed':renamed,'registry':dict(registry),'shared_declarations':shared,'component_counts':dict(collections.Counter(x['tag'] for x in a['children'])),'metadata':ma['attrs'],'module_application_metadata':[x['attrs'] for x in ma['children'] if x['tag']=='meta-data'],'manifest_values':values}
 (outdir/'manifest-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
 (outdir/'AndroidManifest.xml').write_bytes(out)
 return report
def index_classes(root):
 out={}
 for f in root.rglob('*.smali'):
  s=f.read_text();n=re.search(r'^\.class (?:.* )?L([^;]+);$',s,re.M).group(1).replace('/','.')
  assert n not in out,n;out[n]=f
 return out
def inject_argument(s,method,hook):
 m=re.search(r'^\.method [^\n]*\b'+re.escape(method)+r'\n(.*?)^\.end method',s,re.M|re.S)
 if not m:return None
 # Insert before first instruction, after register declarations and labels/debug directives.
 q=re.search(r'^    (?![.#:\s])\S+.*$',m.group(1),re.M);assert q,method
 at=m.start(1)+q.start()
 return s[:at]+f'    invoke-static/range {{p1 .. p1}}, {BRIDGE}->{hook}(Landroid/content/Context;)Landroid/content/Context;\n    move-result-object p1\n\n'+s[at:]
def patch_module(root,report,ev):
 idx=index_classes(root)
 renamed=report['renamed'];reg=report['registry']
 # Rename only duplicate registered component classes and their nested types,
 # plus exact descriptor/dotted string references in this module, not app package identity.
 def relocate_name(n):
  for old,new in renamed.items():
   if n==old or n.startswith(old+'$'):return new+n[len(old):]
  return n
 replacements={}
 for n in idx:
  k=relocate_name(n)
  if k!=n:
   replacements['L'+n.replace('.','/')+';']='L'+k.replace('.','/')+';'
   replacements['"'+n+'"']='"'+k+'"'
 for a,b in report['manifest_values'].items():
  if a not in renamed:replacements['"'+a+'"']='"'+b+'"'
 # Profile assets and native datastore library have identical paths across apps.
 replacements.update({'"dexopt/baseline.prof"':'"pq_pulda_dexopt/baseline.prof"','"dexopt/baseline.profm"':'"pq_pulda_dexopt/baseline.profm"','"datastore_shared_counter"':'"pq_pulda_datastore_shared_counter"'})
 pattern=re.compile('|'.join(re.escape(x) for x in sorted(replacements,key=len,reverse=True)))
 counts=collections.Counter()
 apis={
  'Landroid/content/res/Resources;->getIdentifier(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)I':'storeResourceIdentifier(Landroid/content/res/Resources;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)I',
  'Landroid/content/res/Resources;->getResourceEntryName(I)Ljava/lang/String;':'storeResourceEntryName(Landroid/content/res/Resources;I)Ljava/lang/String;',
  'Landroid/content/res/Resources;->getResourceName(I)Ljava/lang/String;':'storeResourceName(Landroid/content/res/Resources;I)Ljava/lang/String;',
  'Landroid/app/Activity;->getApplication()Landroid/app/Application;':'storeActivityApplication(Landroid/app/Activity;)Landroid/app/Application;',
  'Landroid/content/pm/PackageManager;->getApplicationInfo(Ljava/lang/String;I)Landroid/content/pm/ApplicationInfo;':'storeApplicationInfo(Landroid/content/pm/PackageManager;Ljava/lang/String;I)Landroid/content/pm/ApplicationInfo;',
  'Landroid/content/pm/PackageManager;->getApplicationInfo(Ljava/lang/String;Landroid/content/pm/PackageManager$ApplicationInfoFlags;)Landroid/content/pm/ApplicationInfo;':'storeApplicationInfoFlags(Landroid/content/pm/PackageManager;Ljava/lang/String;Landroid/content/pm/PackageManager$ApplicationInfoFlags;)Landroid/content/pm/ApplicationInfo;'
 }
 for name,f in list(idx.items()):
  s=f.read_text();original=s
  def sub(m):
   counts['relocated_literal_or_descriptor']+=1;return replacements[m.group()]
  s=pattern.sub(sub,s)
  for old,new in apis.items():
   p=re.compile(r'(?m)^(\s*)invoke-virtual(/range)?(\s+\{[^}]*\},\s*)'+re.escape(old)+r'$')
   s,n=p.subn(lambda m:m[1]+'invoke-static'+(m[2] or '')+m[3]+BRIDGE+'->'+new,s);counts[new.split('(')[0]]+=n
  if s!=original:f.write_text(s)
  new=relocate_name(name)
  if new!=name:
   group=f.relative_to(root).parts[0];dest=root/group/(new.replace('.','/')+'.smali')
   dest.parent.mkdir(parents=True,exist_ok=True);f.rename(dest)
 idx=index_classes(root)
 assert len(idx)==8386,len(idx)
 def parent(s):return re.search(r'^\.super L([^;]+);$',s,re.M).group(1)
 for kind in ('activity','service'):
  for name in reg[kind]:
   f=idx[name];s=f.read_text();hook='wrapStoreActivityContext' if kind=='activity' else 'wrapStoreComponentContext'
   m=inject_argument(s,'attachBaseContext(Landroid/content/Context;)V',hook)
   if m is None:
    m=s+f'\n.method protected attachBaseContext(Landroid/content/Context;)V\n    .locals 0\n    invoke-static/range {{p1 .. p1}}, {BRIDGE}->{hook}(Landroid/content/Context;)Landroid/content/Context;\n    move-result-object p1\n    invoke-super/range {{p0 .. p1}}, L{parent(s)};->attachBaseContext(Landroid/content/Context;)V\n    return-void\n.end method\n'
   f.write_text(m);counts[kind+'_context']+=1
 for name in reg['provider']:
  f=idx[name];s=f.read_text()
  m=inject_argument(s,'attachInfo(Landroid/content/Context;Landroid/content/pm/ProviderInfo;)V','wrapStoreProviderContext')
  if m is None:
   m=s+f'\n.method public attachInfo(Landroid/content/Context;Landroid/content/pm/ProviderInfo;)V\n    .locals 0\n    invoke-static/range {{p1 .. p1}}, {BRIDGE}->wrapStoreProviderContext(Landroid/content/Context;)Landroid/content/Context;\n    move-result-object p1\n    invoke-super/range {{p0 .. p2}}, L{parent(s)};->attachInfo(Landroid/content/Context;Landroid/content/pm/ProviderInfo;)V\n    return-void\n.end method\n'
  f.write_text(m);counts['provider_context']+=1
 for name in reg['receiver']:
  f=idx[name];s=f.read_text()
  m=inject_argument(s,'onReceive(Landroid/content/Context;Landroid/content/Intent;)V','wrapStoreComponentContext')
  assert m is not None,name
  f.write_text(m);counts['receiver_context']+=1
 assert counts['storeResourceIdentifier']==29,counts
 assert counts['storeActivityApplication']==13,counts
 (ev/'runtime-patch.json').write_text(json.dumps(dict(counts),indent=2))
 print('PULDA_PATCH',dict(counts))
def patch_host(root):
 p=next(root.rglob('com/mathpresso/qanda/app/App.smali'));s=p.read_text()
 sup=re.search(r'^\.super (L[^;]+;)$',s,re.M).group(1)
 assert not re.search(r'^\.method .*\battachBaseContext\(',s,re.M)
 s+=f'\n.method protected attachBaseContext(Landroid/content/Context;)V\n    .locals 0\n    invoke-static/range {{p0 .. p1}}, {BRIDGE}->beforeEbookAttach(Landroid/app/Application;Landroid/content/Context;)V\n    invoke-super/range {{p0 .. p1}}, {sup}->attachBaseContext(Landroid/content/Context;)V\n    return-void\n.end method\n'
 m=re.search(r'^\.method public final onCreate\(\)V\n(.*?)^\.end method',s,re.M|re.S);assert m
 body=m.group(1)
 q=re.search(r'^    (?![.#:\s])\S+.*$',body,re.M);assert q
 body=body[:q.start()]+f'    invoke-static/range {{p0 .. p0}}, {BRIDGE}->beforeEbookOnCreate(Landroid/app/Application;)V\n\n'+body[q.start():]
 body=re.sub(r'(?m)^    return-void$',f'    invoke-static/range {{p0 .. p0}}, {BRIDGE}->afterEbookOnCreate(Landroid/app/Application;)V\n    return-void',body)
 s=s[:m.start(1)]+body+s[m.end(1):];p.write_text(s)
def registry_java(report,src):
 def method(n,values):
  return 'static boolean '+n+'(String name){switch(name){'+''.join('case '+json.dumps(v)+':' for v in values)+'return true;default:return false;}}'
 reg=report['registry']
 (src/'StoreActivityRegistry.java').write_text('package kr.reader.unified; final class StoreActivityRegistry{'+method('contains',reg['activity'])+'}')
 (src/'StoreComponentRegistry.java').write_text('package kr.reader.unified; final class StoreComponentRegistry{'+''.join(method(k,reg[k]) for k in ('provider','service','receiver'))+'}')
def java_sources(report,src,pool,probe):
 src.mkdir(parents=True,exist_ok=True)
 for name in ('ModuleFiles.java','ModuleLoader.java','ModuleContext.java'):
  s=(SOURCE/'startup-init-trial'/name).read_text()
  if name=='ModuleFiles.java':s=s.replace('!owner.equals("store")&&!owner.equals("ebook")','!owner.equals("pulda")')
  (src/name).write_text(s)
 (src/'ModuleActivityFactory.java').write_text((SOURCE/'ebook-host-trial/ModuleActivityFactory.java').read_text())
 # Reuse the exact proven resource/context and bridge implementation, adapted
 # only to the actual application metadata, lifecycle and names.
 rm=(SOURCE/'unified-resource-trial/src/ModuleResources.java').read_text().replace('ks_store_callgate_usim_not_exist','pq_pulda_'+probe[0])
 rm=rm.replace('result.theme=defaultThemeId;','result.theme=defaultThemeId;\n        result.metaData=StorePoolMetadata.metadata();')
 (src/'ModuleResources.java').write_text(rm)
 attrs=report['metadata'];icon=attrs['icon'][1] if isinstance(attrs['icon'],tuple) else attrs['icon']['value']
 label=attrs['label'];assert isinstance(label,str)
 def val(x):
  if isinstance(x,str):return ('putString',json.dumps(x,ensure_ascii=True))
  t,v=x if isinstance(x,tuple) else (x['type'],x['value'])
  return ('putBoolean','true' if v else 'false') if t==18 else ('putInt',hex(v))
 meta=[]
 for a in report['module_application_metadata']:
  kind,v=val(a['value']);meta.append('b.'+kind+'('+json.dumps(a['name'])+','+v+');')
 (src/'StorePoolMetadata.java').write_text('package kr.reader.unified; final class StorePoolMetadata {static final int THEME=0,ICON='+hex(icon)+',PROBE='+hex(probe[1])+';static final String LABEL='+json.dumps(label,ensure_ascii=True)+'; static android.os.Bundle metadata(){android.os.Bundle b=new android.os.Bundle();'+''.join(meta)+'return b;}}')
 bridge=(SOURCE/'unified-resource-trial/floating/StartupTrialBridge.java').read_text()
 bridge=bridge.replace('"store"','"pulda"').replace('callgate_usim_not_exist',probe[0]).replace('ks_store_','pq_pulda_').replace('substring(9)','substring(9)').replace('"testmungo.store"','"'+MODULE+'"')
 # Flutter passes references such as @mipmap/ic_launcher. Strip the
 # reference marker before splitting [package:]type/entry, only for Pulda.
 local_decl='String local=name;'
 if bridge.count(local_decl)!=1:
  raise ValueError('Unexpected resource lookup template in StartupTrialBridge')
 bridge=bridge.replace(local_decl,
  'String local=(name.startsWith("@") && name.indexOf("/")>1) ? name.substring(1) : name;')
 # Qanda has a documented :phoenix process; retain original behavior there.
 bridge=bridge.replace('if(files!=null)return;','if(!base.getPackageName().equals(Application.getProcessName())||files!=null)return;')
 bridge=bridge.replace('if(complete)return;\n        requireStoreProviderLoader();','if(!ebook.getPackageName().equals(Application.getProcessName())||complete)return;\n        requireStoreProviderLoader();')
 bridge=bridge.replace('if(complete)return;\n        complete=true;','if(!ebook.getPackageName().equals(Application.getProcessName())||complete)return;\n        complete=true;')
 bridge=bridge.replace('new Instrumentation().newApplication(files.loader,"testmungo.mok.android.common.MainApplication",context)','Instrumentation.newApplication(PuldaApplication.class,context)')
 bridge=bridge.replace('wrapStoreActivityContext(Context base,int defaultTheme)','wrapStoreActivityContext(Context base)').replace('int theme=defaultTheme==0?resources.defaultThemeId:defaultTheme;','int theme=resources.defaultThemeId;')
 # Forward lifecycle callbacks that module SDKs registered on their own Application.
 for n,params,args in [('Created','Activity a,Bundle b','a,b'),('Started','Activity a','a'),('Resumed','final Activity a','a'),('Paused','Activity a','a'),('Stopped','Activity a','a'),('SaveInstanceState','Activity a,Bundle b','a,b'),('Destroyed','Activity a','a')]:
  target='public void onActivity'+n+'('+params+'){'
  assert target in bridge,target
  forward='if(StoreActivityRegistry.contains(a.getClass().getName()))((PuldaApplication)store).forward(c->c.onActivity'+n+'('+args+'));'
  bridge=bridge.replace(target,target+forward)
 bridge=bridge[:-2]+'''
    public static android.content.pm.ApplicationInfo storeApplicationInfo(android.content.pm.PackageManager pm,String name,int flags) throws android.content.pm.PackageManager.NameNotFoundException {
        android.content.pm.ApplicationInfo a=pm.getApplicationInfo(name,flags);
        return hostPackage.equals(name)?resources.resourceMetadata(a):a;
    }
    public static android.content.pm.ApplicationInfo storeApplicationInfoFlags(android.content.pm.PackageManager pm,String name,android.content.pm.PackageManager.ApplicationInfoFlags flags) throws android.content.pm.PackageManager.NameNotFoundException {
        android.content.pm.ApplicationInfo a=pm.getApplicationInfo(name,flags);
        return hostPackage.equals(name)?resources.resourceMetadata(a):a;
    }
}
'''
 (src/'StartupTrialBridge.java').write_text(bridge)
 (src/'PuldaApplication.java').write_text('''package kr.reader.unified;
import android.app.Application;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.function.Consumer;
public final class PuldaApplication extends Application {
 private final CopyOnWriteArrayList<ActivityLifecycleCallbacks> callbacks=new CopyOnWriteArrayList<>();
 @Override public void registerActivityLifecycleCallbacks(ActivityLifecycleCallbacks c){callbacks.addIfAbsent(c);}
 @Override public void unregisterActivityLifecycleCallbacks(ActivityLifecycleCallbacks c){callbacks.remove(c);}
 void forward(Consumer<ActivityLifecycleCallbacks> event){for(ActivityLifecycleCallbacks c:callbacks)event.accept(c);}
}''')
 menu=(SOURCE/'unified-resource-trial/floating/FloatingSwitchMenu.java').read_text()
 menu=menu.replace('testmungo.mok.android.ui.activity.main.MainActivity',MODULE_MAIN).replace('com.kyobo.ebook.common.b2c.ui.mainV3.activity.MainV3Activity',HOST_MAIN).replace('교보문고','풀다').replace('교보eBook','콴다')
 (src/'FloatingSwitchMenu.java').write_text(menu)
 registry_java(report,src)
def run(cmd,log):
 with log.open('wb') as f:r=subprocess.run([str(x) for x in cmd],stdout=f,stderr=subprocess.STDOUT)
 if r.returncode:raise RuntimeError(f'{cmd[0]} exit={r.returncode}: {log}')
def package(host,mod,pool,host_dex,host_dex_name,module_dex,bridge_dex,out,ev):
 nested=out.parent/'pulda-module.apk'
 with zipfile.ZipFile(mod) as m,zipfile.ZipFile(nested,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
  for i in m.infolist():
   n=i.filename
   if sig(n) or n=='resources.arsc' or n.startswith(('res/','assets/')):continue
   d=(module_dex/n).read_bytes() if re.fullmatch(r'classes\d*\.dex',n) else (pool/'pulda-manifest.xml').read_bytes() if n=='AndroidManifest.xml' else m.read(i)
   z.writestr(copy.copy(i),d)
 for p in module_dex.glob('classes*.dex'):
  with zipfile.ZipFile(nested) as z:assert p.name in z.namelist()
 with zipfile.ZipFile(host) as h,zipfile.ZipFile(mod) as m,zipfile.ZipFile(pool/'pulda-res.zip') as r,zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
  existing=set(h.namelist())
  for i in h.infolist():
   n=i.filename
   if sig(n):continue
   data=host_dex.read_bytes() if n==host_dex_name else (ev/'AndroidManifest.xml').read_bytes() if n=='AndroidManifest.xml' else (pool/'resources.arsc').read_bytes() if n=='resources.arsc' else h.read(i)
   z.writestr(copy.copy(i),data)
  assert 'classes7.dex' not in existing
  z.write(bridge_dex,'classes7.dex')
  for n in r.namelist():
   assert n not in existing;z.writestr(n,r.read(n))
  asset_collisions=[];native_added=[]
  for i in m.infolist():
   n=i.filename
   if n.endswith('/'):continue
   if n.startswith('assets/'):
    dest=n
    if n in existing:
     assert n in ('assets/dexopt/baseline.prof','assets/dexopt/baseline.profm'),n
     dest=n.replace('assets/dexopt/','assets/pq_pulda_dexopt/');asset_collisions.append([n,dest])
    info=copy.copy(i);info.filename=dest;z.writestr(info,m.read(i))
   elif n.startswith('lib/'):
    dest=n
    if n in existing:
     assert n=='lib/arm64-v8a/libdatastore_shared_counter.so' and h.read(n)==m.read(n),n
     dest=n.replace('libdatastore_shared_counter.so','libpq_pulda_datastore_shared_counter.so')
    z.writestr(dest,m.read(i),compress_type=zipfile.ZIP_STORED);native_added.append(dest)
  z.write(nested,'assets/modules/pulda/base.apk',compress_type=zipfile.ZIP_STORED)
  z.writestr('assets/modules/pulda/parts.tsv','base.apk\t'+hashlib.sha256(nested.read_bytes()).hexdigest()+'\n')
 with zipfile.ZipFile(host) as h,zipfile.ZipFile(out) as z:
  unchanged=[n for n in h.namelist() if not sig(n) and n not in ('AndroidManifest.xml','resources.arsc',host_dex_name)]
  assert all(h.read(n)==z.read(n) for n in unchanged)
  assert z.testzip() is None
 (ev/'package-report.json').write_text(json.dumps({'host_payloads_preserved':len(unchanged),'changed_host_dex':host_dex_name,'assets_collisions':asset_collisions,'native_added':native_added},indent=2))