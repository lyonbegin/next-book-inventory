"""Compile two isolated entry points. Only the adapter classes go into each DEX.
The compile-time declarations are checked against the signed guest APKs below.
"""
from pathlib import Path
import hashlib, subprocess, tempfile
ROOT=Path(__file__).resolve().parent
API={
    'millie':('MillieApplication','android/support/v4/soft/ApplicationMain.java',
        'package android.support.v4.soft; public class ApplicationMain extends android.app.Application {}'),
    'willa':('WillaStartupProvider','o2/a.java',
        'package o2; public final class a { public final java.util.HashMap<?,?> a=null; '
        'public static native a c(android.content.Context ctx); public native void a(android.os.Bundle meta); }')
}
EXPECTED={'millie':'08150703bbe978c938f3c267fcdaca94b969db609e2e92fdc2fffa2f20f2b3c9',
          'willa':'b3e852ec3e4ca9ed6ab7dc8ade41574e40b428675a106a624b99f3b68a486b87'}
def compile_adapters(sdk,bt,bridge):
    result={}
    for owner,(name,file,signature) in API.items():
        with tempfile.TemporaryDirectory() as tmp:
            w=Path(tmp)
            header=w/file
            header.parent.mkdir(parents=True)
            header.write_text(signature)
            classes=w/'classes'
            classes.mkdir()
            subprocess.run(['javac','-source','8','-target','8','-proc:none','-encoding','UTF-8',
                '-bootclasspath',str(sdk),'-classpath',str(bridge),'-d',str(classes),
                str(header),str(ROOT/'adapters'/(name+'.java'))],check=True)
            dex=w/'dex'
            dex.mkdir()
            subprocess.run([str(bt/'d8'),'--lib',str(sdk),'--classpath',str(bridge),
                '--classpath',str(classes),'--min-api','30','--output',str(dex),
                str(classes/'kr/reader/adapter'/(name+'.class'))],check=True)
            result['assets/reader-bootstrap/'+owner+'.dex']=(dex/'classes.dex').read_bytes()
    return result

def verify_base(name,stream):
    if hashlib.file_digest(stream,'sha256').hexdigest()!=EXPECTED[name]:
        raise ValueError('Recheck the startup API before using a different '+name+' base')
