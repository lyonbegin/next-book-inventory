"""Check actual signed APK wiring with Androguard 4.1.3. No Android runtime is simulated."""
import hashlib, io, sys
from zipfile import ZipFile
from pathlib import Path
from loguru import logger
from androguard.core.dex import DEX
from androguard.core.apk import APK
from reader_adapters import verify_base
logger.remove()

def check(apk):
    result=APK(str(apk))
    assert result.is_valid_APK() and result.get_package()=='com.kyobo.ebook.common.b2c'
    assert result.get_main_activity()=='testmungo.mok.android.ui.activity.intro.IntroActivity'
    ns='{http://schemas.android.com/apk/res/android}'
    alias='kr.reader.unified.alias.willa.androidx.startup.InitializationProvider'
    p,=[p for p in result.get_android_manifest_xml().findall('application/provider') if p.get(ns+'name')==alias]
    assert p.get(ns+'process')==':willa'
    names={m.get(ns+'name') for m in p.findall('meta-data') if m.get(ns+'value')=='androidx.startup'}
    assert 'androidx.work.WorkManagerInitializer' in names and len(names)==4
    print('Willa alias metadata',sorted(names))
    def method(c,n):
        return next(x for x in c.get_methods() if x.get_name()==n)
    def body(c,n):
        return '\n'.join(x.get_output() for x in method(c,n).get_instructions())
    def ordered(text,*parts):
        pos=0
        for part in parts:pos=text.index(part,pos)+len(part)
    with ZipFile(apk) as z:
        for owner in ['millie','willa']:
            with z.open('assets/modules/'+owner+'/base.apk') as f:verify_base(owner,f)
        with ZipFile(io.BytesIO(z.read('assets/modules/millie/base.apk'))) as m:
            assert len(m.read('assets/blitz.css'))>0
            original=DEX(m.read('classes.dex')).get_class('Landroid/support/v4/soft/ApplicationMain;')
            assert 'final' not in original.get_access_flags_string()
            for name in ['attachBaseContext','onCreate']:
                assert 'final' not in method(original,name).get_access_flags_string()
        with ZipFile(io.BytesIO(z.read('assets/modules/willa/base.apk'))) as w:
            dx=DEX(w.read('classes.dex'))
            obj=dx.get_class('Lo2/a;')
            assert 'public' in obj.get_access_flags_string()
            assert {('a','(Landroid/os/Bundle;)V'),('c','(Landroid/content/Context;)Lo2/a;')} <= {
                (m.get_name(),m.get_descriptor()) for m in obj.get_methods() if 'public' in m.get_access_flags_string()}
            assert any(f.get_name()=='a' and f.get_descriptor()=='Ljava/util/HashMap;' and 'public' in f.get_access_flags_string() for f in obj.get_fields())
        m,=DEX(z.read('assets/reader-bootstrap/millie.dex')).get_classes()
        w,=DEX(z.read('assets/reader-bootstrap/willa.dex')).get_classes()
        assert m.get_superclassname()==original.get_name()
        ordered(body(m,'attachBaseContext'),'->beforeMillieAttach','->attachBaseContext','MILLIE_ATTACH_RETURN')
        ordered(body(w,'onCreate'),alias,'->getProviderInfo','Lo2/a;->c(','Lo2/a;->a(','->containsKey')
        bridge=DEX(z.read('classes7.dex'))
        rt=bridge.get_class('Lkr/reader/unified/GuestRuntime;')
        fac=bridge.get_class('Lkr/reader/unified/ModuleActivityFactory;')
        assert m.get_name()[1:-1].replace('/','.') in body(rt,'applicationName')
        assert w.get_name()[1:-1].replace('/','.') in body(rt,'providerName')
        ordered(body(rt,'beforeMillieAttach'),'->apply','->getAssets','blitz.css')
        ordered(body(fac,'instantiateProvider'),'->prepareResources','->providerName','->instantiateProvider')
        print('Verified both guest entry points and original DEX signatures')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O')
    check(Path(sys.argv[1]))
