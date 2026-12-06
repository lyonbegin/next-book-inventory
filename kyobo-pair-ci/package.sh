#!/usr/bin/env bash
set -euo pipefail
root="$RUNNER_TEMP/kyobo-pair"
BT="$ANDROID_HOME/build-tools/35.0.0"
SDK="$ANDROID_HOME/platforms/android-35/android.jar"
cd "$root"
mkdir -p factory-classes factory-dex
javac --release 8 -cp "$SDK" -d factory-classes "$GITHUB_WORKSPACE/kyobo-pair-ci/PairFactory.java"
"$BT/d8" --lib "$SDK" --min-api 28 --output factory-dex factory-classes/kr/hitel/kyobopair/qa/PairFactory.class
python3 - <<'PY'
import zipfile, pathlib, json, hashlib
root=pathlib.Path('.')
with zipfile.ZipFile('package.zip') as src, zipfile.ZipFile('unsigned.apk','w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as out:
    names=[n for n in src.namelist() if not n.endswith('/') and n!='manifest-report.json']
    assert len(names)==len(set(names))
    for n in names:
        out.writestr(n,src.read(n),compress_type=zipfile.ZIP_STORED if n=='resources.arsc' or n.startswith('lib/') else zipfile.ZIP_DEFLATED)
    dex=list((root/'link/combined-dex').glob('classes*.dex'))
    assert len(dex)==8
    for p in dex:out.write(p,p.name)
    out.write('factory-dex/classes.dex','classes9.dex')
with zipfile.ZipFile('unsigned.apk') as out:
    assert out.testzip() is None
    print('PACKAGED DEX:',[n for n in out.namelist() if n.endswith('.dex')])
    print('PACKAGED ARM64 LIBS:',len([n for n in out.namelist() if n.startswith('lib/arm64-v8a/')]))
PY
"$BT/zipalign" -P 16 -f 4 unsigned.apk aligned.apk
keytool -genkeypair -keystore qa.jks -storepass android -keypass android -alias qa -dname 'CN=Local Integration QA' -keyalg RSA -keysize 2048 -validity 7
"$BT/apksigner" sign --ks qa.jks --ks-pass pass:android --key-pass pass:android --out candidate.apk aligned.apk
"$BT/apksigner" verify --verbose candidate.apk
"$BT/zipalign" -c -P 16 4 candidate.apk
"$BT/aapt2" dump badging candidate.apk > "$GITHUB_WORKSPACE/evidence/candidate-badging.txt"
"$BT/aapt2" dump xmltree --file AndroidManifest.xml candidate.apk > "$GITHUB_WORKSPACE/evidence/candidate-manifest.txt"
sha256sum candidate.apk | tee "$GITHUB_WORKSPACE/evidence/candidate.sha256"
ls -lh candidate.apk
echo PACKAGING_SIGNING_PASS
