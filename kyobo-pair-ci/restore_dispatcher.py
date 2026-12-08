"""Restore the proven missing MainDispatcherFactory registration in the exact cached APK."""
import hashlib, pathlib, sys, zipfile
source, target = map(pathlib.Path, sys.argv[1:])
expected = 'b78bc694377347d683c28a71a8718054a57f057eb96f872ded029d3d2082001b'
if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
    raise SystemExit('Unexpected input: refusing to patch a different APK')
service = 'META-INF/services/hitel.kyobopair.ebook.kotlinx.coroutines.internal.q'
with zipfile.ZipFile(source) as src:
    names = src.namelist()
    assert len(names) == len(set(names))
    assert service not in names
    # The prior DEX audit proves U5.a implements this relocated interface.
    # Preserve every payload byte; ZIP rewriting drops the old APK signing block.
    with zipfile.ZipFile(target, 'w') as dst:
        for info in src.infolist():
            upper = info.filename.upper()
            if upper.startswith('META-INF/') and (upper.endswith(('.SF', '.RSA', '.DSA', '.EC')) or upper == 'META-INF/MANIFEST.MF'):
                continue
            dst.writestr(info, src.read(info.filename))
        dst.writestr(service, b'U5.a\n')
with zipfile.ZipFile(source) as src, zipfile.ZipFile(target) as dst:
    assert dst.testzip() is None
    for name in dst.namelist():
        if name != service:
            assert src.read(name) == dst.read(name), name
    assert dst.read(service) == b'U5.a\n'
print('DISPATCHER_REGISTRATION_RESTORED; runtime validation pending')
