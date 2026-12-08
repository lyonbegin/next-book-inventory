#!/usr/bin/env bash
set -euo pipefail
root="$RUNNER_TEMP/kyobo-original-owner-probe"
original="$RUNNER_TEMP/kyobo-originals"
bt="$ANDROID_HOME/build-tools/35.0.0"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
mkdir -p "$root/assets/store" "$root/assets/ebook" "$root/host-classes" "$root/host-dex"
cp "$original/store.apk" "$root/assets/store/base.apk"
cp "$original/ebook/"*.apk "$root/assets/ebook/"
export ROOT="$root" AAPT2="$bt/aapt2"
python3 - <<'PY'
import hashlib, os, pathlib, re, struct, subprocess, zipfile
root=pathlib.Path(os.environ["ROOT"],"assets")
aapt=os.environ["AAPT2"]
def u32(b,i):return struct.unpack_from("<I",b,i)[0]
def dex_names(b):
    if not b.startswith(b"dex\n"):raise ValueError("nonstandard DEX")
    string_count,strings,types_count,types=struct.unpack_from("<4I",b,56)
    count,defs=struct.unpack_from("<2I",b,96)
    for i in range(count):
        type_idx=u32(b,defs+32*i)
        if type_idx>=types_count:raise ValueError("bad type index")
        sid=u32(b,types+4*type_idx)
        if sid>=string_count:raise ValueError("bad string index")
        off=u32(b,strings+4*sid)
        while b[off]&128:off+=1
        off+=1
        text=b[off:b.index(b"\x00",off)].decode("utf-8","surrogatepass")
        if not text.startswith("L") or not text.endswith(";"):raise ValueError("bad descriptor")
        yield text[1:-1].replace("/",".")
def dump(*args):
    return subprocess.check_output([aapt,*args],text=True,errors="replace")
def normalize(pkg,name):
    return pkg+name if name.startswith(".") else pkg+"."+name if "." not in name else name
def resolve_launcher(manifest,pkg,preferred):
    # Parse AAPT2's indentation tree, including nested intent filters and aliases.
    roots=[]; stack=[]
    for line in manifest.splitlines():
        m=re.match(r"^(\s*)E:\s+([\w-]+)",line)
        if m:
            depth=len(m.group(1))
            while stack and stack[-1][0]>=depth:stack.pop()
            node={"tag":m.group(2),"attrs":{},"children":[]}
            (stack[-1][1]["children"] if stack else roots).append(node)
            stack.append((depth,node))
        elif stack:
            m=re.match(r'\s*A:\s+(?:android:)?([\w-]+)(?:\(0x[0-9a-fA-F]+\))?="([^"]*)"',line)
            if m:stack[-1][1]["attrs"][m.group(1)]=m.group(2)
    def walk(nodes):
        for n in nodes:
            yield n
            yield from walk(n["children"])
    candidates=[]
    for node in walk(roots):
        if node["tag"] not in ("activity","activity-alias"):continue
        a=node["attrs"]
        if not a.get("name"):continue
        name=normalize(pkg,a["name"])
        target=normalize(pkg,a.get("targetActivity",a["name"]))
        for filt in node["children"]:
            if filt["tag"]!="intent-filter":continue
            actions={c["attrs"].get("name") for c in filt["children"] if c["tag"]=="action"}
            cats={c["attrs"].get("name") for c in filt["children"] if c["tag"]=="category"}
            if "android.intent.action.MAIN" in actions and "android.intent.category.LAUNCHER" in cats:
                candidates.append((name,target))
    print("MANIFEST_LAUNCHER_CANDIDATES",pkg,candidates,flush=True)
    if preferred:
        normalized=normalize(pkg,preferred)
        match=[target for name,target in candidates if name==normalized]
        if match:return match[0]
        if any(n["tag"]=="activity" and normalize(pkg,n["attrs"].get("name",""))==normalized for n in walk(roots)):return normalized
    if len(candidates)==1:return candidates[0][1]
    # Choose the alias actually observed on the unchanged original installed APK.
    observed=normalize(pkg,".ui.introV2.IntroV2DefaultAlias") if pkg=="com.kyobo.ebook.common.b2c" else normalize(pkg,".ui.activity.intro.IntroActivity")
    match=[target for name,target in candidates if name==observed]
    if len(match)==1:return match[0]
    raise ValueError("unresolved original launcher "+pkg+" "+str(candidates))
owner_names={}
for owner in ("store","ebook"):
    folder=root/owner
    apks=sorted(folder.glob("*.apk"),key=lambda p:(p.name!="base.apk",p.name))
    assert len(apks)==(1 if owner=="store" else 4), (owner,apks)
    names=set(); parts=[]; count=0
    for apk in apks:
        parts.append(apk.name+"\t"+hashlib.file_digest(apk.open("rb"),"sha256").hexdigest())
        with zipfile.ZipFile(apk) as z:
            for name in z.namelist():
                if re.fullmatch(r"classes(?:[0-9]+)?\.dex",name):
                    classes=list(dex_names(z.read(name)))
                    if names.intersection(classes) or len(classes)!=len(set(classes)):raise ValueError("duplicate in owner "+owner)
                    names.update(classes);count+=1
    (folder/"parts.tsv").write_text("\n".join(parts)+"\n")
    (folder/"classes.txt").write_text("\n".join(sorted(names))+"\n",encoding="utf-8")
    owner_names[owner]=names
    base=str(folder/"base.apk")
    pkg=dump("dump","packagename",base).strip()
    badging=dump("dump","badging",base)
    m=re.search(r"launchable-activity: name='([^']+)'",badging)
    entry=resolve_launcher(dump("dump","xmltree","--file","AndroidManifest.xml",base),pkg,m.group(1) if m else None)
    if entry.startswith("."):entry=pkg+entry
    elif "." not in entry:entry=pkg+"."+entry
    if entry not in names:raise ValueError("launcher class not in own DEX: "+owner+" "+entry)
    (folder/"entry.txt").write_text(entry+"\n")
    res=dump("dump","resources",base)
    strings=re.findall(r"resource\s+0x[0-9a-fA-F]+\s+(?:[^\s:]+:)?string/([A-Za-z0-9_.$]+)",res)
    if not strings:raise ValueError("no declared original string resource "+owner)
    key=next((x for x in ("app_name","application_name","app_label") if x in strings),strings[0])
    (folder/"resource.txt").write_text(pkg+"\tstring\t"+key+"\n")
    print("OWNER_INPUT",owner,"parts",len(apks),"dex",count,"classes",len(names),"launcher",entry,"resource",pkg+":string/"+key,flush=True)
shared=owner_names["store"]&owner_names["ebook"]
name=next((x for x in ("kotlin.Unit","kotlin.jvm.internal.Intrinsics","androidx.annotation.Keep") if x in shared),None)
if not name:raise ValueError("no known benign shared class found")
(root/"shared-class.txt").write_text(name+"\n")
print("ORIGINAL_SHARED_NAMES",len(shared),"PROBE_CLASS",name,flush=True)
PY
src=kyobo-isolation-qa/src/kr/hitel/isolation
javac --release 8 -cp "$sdk" -d "$root/host-classes" "$src/OwnedDexClassLoader.java" "$src/CapsuleRuntime.java" "$src/OriginalOwnerProbe.java"
jar cf "$root/host.jar" -C "$root/host-classes" .
"$bt/d8" --lib "$sdk" --min-api 30 --output "$root/host-dex" "$root/host.jar"
cat > "$root/AndroidManifest.xml" <<'EOF'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="kr.hitel.isolation.originalqa">
 <uses-sdk android:minSdkVersion="30" android:targetSdkVersion="34"/>
 <application android:label="Original owner QA" android:theme="@android:style/Theme.Material.Light.NoActionBar" android:allowBackup="false" android:debuggable="false">
  <activity android:name="kr.hitel.isolation.OriginalOwnerProbe$Launcher" android:exported="true"/>
  <service android:name="kr.hitel.isolation.OriginalOwnerProbe$Store" android:process=":store" android:exported="false"/>
  <service android:name="kr.hitel.isolation.OriginalOwnerProbe$Ebook" android:process=":ebook" android:exported="false"/>
 </application>
</manifest>
EOF
"$bt/aapt2" link -I "$sdk" --manifest "$root/AndroidManifest.xml" -o "$root/unsigned.apk"
python3 - <<'PY'
import pathlib, os, zipfile, hashlib
root=pathlib.Path(os.environ["ROOT"])
with zipfile.ZipFile(root/"unsigned.apk","a") as z:
    z.write(root/"host-dex/classes.dex","classes.dex",compress_type=zipfile.ZIP_DEFLATED)
    for p in sorted((root/"assets").rglob("*")):
        if p.is_file():z.write(p,"assets/"+p.relative_to(root/"assets").as_posix(),compress_type=zipfile.ZIP_STORED if p.suffix==".apk" else zipfile.ZIP_DEFLATED)
PY
"$bt/zipalign" -f 4 "$root/unsigned.apk" "$root/aligned.apk"
keytool -genkeypair -noprompt -keystore "$root/qa.jks" -storepass android -keypass android -alias qa -dname 'CN=Private Original Owner QA' -keyalg RSA -keysize 2048 -validity 3650
"$bt/apksigner" sign --ks "$root/qa.jks" --ks-pass pass:android --out "$root/candidate.apk" "$root/aligned.apk"
"$bt/apksigner" verify --verbose "$root/candidate.apk"
"$bt/zipalign" -c 4 "$root/candidate.apk"
python3 - <<'PY'
import pathlib,os,hashlib,zipfile
root=pathlib.Path(os.environ["ROOT"])
with zipfile.ZipFile(root/"candidate.apk") as z:
    for p in sorted((root/"assets").rglob("*.apk")):
        with z.open("assets/"+p.relative_to(root/"assets").as_posix()) as f:
            assert hashlib.file_digest(f,"sha256").hexdigest()==hashlib.file_digest(p.open("rb"),"sha256").hexdigest(),p
            print("PACKAGED_ORIGINAL_IDENTICAL",p.relative_to(root/"assets"),p.stat().st_size)
size=(root/"candidate.apk").stat().st_size
assert size>100_000_000
print("ORIGINAL_PAYLOAD_QA_APK_BYTES",size)
print("ORIGINAL_PAYLOAD_QA_APK_SHA256",hashlib.file_digest((root/"candidate.apk").open("rb"),"sha256").hexdigest())
print("QA_SCOPE original_activity_launch=false original_ui=false original_functions=false")
PY
adb shell svc wifi disable
adb shell svc data disable
adb install --no-incremental "$root/candidate.apk"
echo ORIGINAL_PAYLOAD_QA_INSTALL_PASS
adb logcat -b all -c
for owner in store ebook; do
    adb shell am force-stop kr.hitel.isolation.originalqa
    adb shell am start -W -n 'kr.hitel.isolation.originalqa/kr.hitel.isolation.OriginalOwnerProbe$Launcher' --es owner "$owner"
    for i in $(seq 1 40); do
        sleep 3
        adb logcat -d -s ORIGINAL_OWNER:I AndroidRuntime:E > "$root/probe-$owner.log"
        if grep -q "OWNER_FAIL $owner" "$root/probe-$owner.log"; then break; fi
        if grep -q "OWNER_PROBE_PASS $owner" "$root/probe-$owner.log"; then break; fi
    done
    cat "$root/probe-$owner.log"
    grep -q "OWNER_PROBE_PASS $owner" "$root/probe-$owner.log" || exit 1
done
echo ORIGINAL_OWNER_REAL_DEX_RESOURCE_PROBE_PASS
echo ORIGINAL_UI_LIFECYCLE_NOT_IMPLEMENTED
