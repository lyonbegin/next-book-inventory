# Pulda + Qanda: Kyobo single resource pool port

Status: source preparation and input analysis, NOT an installable integrated APK.

Host decision: Qanda 7.4.82 (com.mathpresso.qanda). Keep its native/React Native
runtime, Application, resource IDs and existing launcher. Pulda 8.9.62
(com.filledu.pulda2) is an added Flutter module; its original main activity is
com.filledu.pulda2.MainActivity and Application is android.app.Application.

Observed inputs: Qanda 3 splits, 6 DEX, 59242 class definitions, 47 ARM64 SO files;
Pulda 4 splits, 2 DEX, 8386 class definitions, 8 ARM64 SO files. Qanda base has
14118 unique resource IDs and density split 253, of which 251 are new, for 14369
distinct IDs. Qanda main=com.mathpresso.qanda.mainV2.ui.MainActivity;
launcher=com.mathpresso.splash.presentation.SplashActivity;
application=com.mathpresso.qanda.app.App.

Both source sets are ARM64. No x86 translation success is assumed. The private
original binaries are not committed to this public repository.

Actual input blocker: Pulda.zip initially listed 303775641 bytes, but subsequent
read has 270614528 bytes and missing ZIP central directory. CRC-verified
AndroidManifest.xml and both DEX were recovered from the intact prefix for
inspection only. The missing 2924299 bytes of the first compressed entry
plus remaining split data cannot be reconstructed from this prefix. A raw file
recovery attempt rejected the 303775641-byte source due to a 104857600-byte
limit. The complete seven APK hashes are pinned in prepare.py. Do not use
the partial file to build.

Confirmed shared Android component names include androidx.startup.InitializationProvider,
com.google.firebase.provider.FirebaseInitProvider, com.android.billingclient.api.ProxyBillingActivity,
com.android.billingclient.api.ProxyBillingActivityV2 and com.google.android.gms.common.api.GoogleApiActivity.
Keep both implementations separate, review registration and provider authorities; do not
silently discard duplicate components. Flutter assets and native libraries require
preserving their exact paths and loader ownership. Do not copy a Kyobo-specific hardcoded
resource probe or registry into these apps.

Run with locally accessible originals and installed tools:
python pulda-qanda-kyobo/prepare.py --qanda Qanda.zip --pulda Pulda.zip --work /private/work/pq --apkeditor /path/APKEditor.jar --apktool /path/apktool.jar
Install androguard==4.1.3, JADX 1.5.3, AAPT2, Diffoscope; use APKEditor split merge.
The script verifies exact input hashes and resource identity, checks unchanged
DEX/assets/native payloads and produces independent tool outputs plus collision
inventory and a single pool candidate. Unsupported resource encodings fail closed.
Runtime integration, manifest collision resolution, bridge compilation, signing
and emulator tests are not yet implemented in this port and are not claimed.
