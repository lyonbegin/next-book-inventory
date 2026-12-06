package kr.hitel.kyobopair.qa;
import android.app.*;
import android.content.*;
public final class PairFactory extends AppComponentFactory {
 private boolean ebook(){String p=Application.getProcessName();return p!=null && p.endsWith(":ebook");}
 private AppComponentFactory delegate(ClassLoader cl) throws ReflectiveOperationException {
   String n=(ebook()?"hitel.kyobopair.ebook.":"")+"androidx.core.app.CoreComponentFactory";
   return (AppComponentFactory)Class.forName(n,true,cl).getDeclaredConstructor().newInstance();
 }
 @Override public Application instantiateApplication(ClassLoader cl,String n) throws InstantiationException,IllegalAccessException,ClassNotFoundException {
   String original=ebook()?"com.kyobo.ebook.common.b2c.B2CApplication":"mok.android.common.MainApplication";
   android.util.Log.i("KY_PAIR_QA","Application dispatch: "+original);
   try{return delegate(cl).instantiateApplication(cl,original);}
   catch(ReflectiveOperationException e){InstantiationException x=new InstantiationException("Original application initialization unavailable");x.initCause(e);throw x;}
 }
 @Override public Activity instantiateActivity(ClassLoader cl,String n,Intent i) throws InstantiationException,IllegalAccessException,ClassNotFoundException {
   try{return delegate(cl).instantiateActivity(cl,n,i);}catch(ReflectiveOperationException e){InstantiationException x=new InstantiationException("Original component factory failed");x.initCause(e);throw x;}
 }
 @Override public Service instantiateService(ClassLoader cl,String n,Intent i) throws InstantiationException,IllegalAccessException,ClassNotFoundException {
   try{return delegate(cl).instantiateService(cl,n,i);}catch(ReflectiveOperationException e){InstantiationException x=new InstantiationException("Original component factory failed");x.initCause(e);throw x;}
 }
 @Override public BroadcastReceiver instantiateReceiver(ClassLoader cl,String n,Intent i) throws InstantiationException,IllegalAccessException,ClassNotFoundException {
   try{return delegate(cl).instantiateReceiver(cl,n,i);}catch(ReflectiveOperationException e){InstantiationException x=new InstantiationException("Original component factory failed");x.initCause(e);throw x;}
 }
 @Override public ContentProvider instantiateProvider(ClassLoader cl,String n) throws InstantiationException,IllegalAccessException,ClassNotFoundException {
   try{return delegate(cl).instantiateProvider(cl,n);}catch(ReflectiveOperationException e){InstantiationException x=new InstantiationException("Original component factory failed");x.initCause(e);throw x;}
 }
}