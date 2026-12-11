# Local integrated APK — static build passed, runtime gate open

All seven original APK part hashes and ZIP CRC verified. The large Pulda base file was recovered into an independent local copy. No original app binaries, integrated APK, private key or raw proprietary SDK metadata were published to this public repository.

- Host: Qanda 7.4.82, com.mathpresso.qanda.
- Module: Pulda 8.9.62, com.filledu.pulda2.
- APKEditor 1.4.3 merged the 3 and 4 parts separately; only split installation metadata xml/splits0 was removed in each. DEX/assets/native input payloads unchanged during split normalization.
- AAPT2 and Apktool both verified 18,686 resource IDs: 14,368 host preserved + 4,318 module relocated, 617 module resource paths. Host config values preserved: 60,659.
- Baksmali/Smali: 1,523 resource references remapped, 174 files, old-ID scan clear within script scope. Runtime changes include 29 name lookup calls, 7 entry-name calls, 9 resource-name calls, 13 Activity application calls, 22 PackageManager application info calls.
- 17 duplicate component names found, 16 executable component classes relocated in module, 1 identical disabled declaration shared.
- Androguard 4.1.3: 59,242 host classes and 293,514 original host method identities preserved; 8,386 module classes retained, 47,039 -> 47,068 module methods (hooks added); 23 new bridge classes; 176 activities, 25 providers, 36 services, 36 receivers.
- Jadx 1.5.3 successfully decompiled final compiled bridge and menu; Diffoscope 259 compared original and unified resource tables (exit 1 = differences).
- Signed APK 510,784,635 bytes; AAPT2: one launcher com.mathpresso.splash.presentation.SplashActivity, ARM64-v8a. Zipalign 16 KiB check and APK signature verification passed.
- Exact runtime source Git blob: 43967988c2cbe4e80b1606b66215e3761c5b3b21; build_local.py Git blob: e3bbaf66c472f5c733195a87d2fe38605790a76b. Both match the local source bytes.
- Build entrypoint: python pulda-qanda-kyobo/build_local.py --qanda /private/Qanda.zip --pulda /private/pulda-splits --work /private/new-empty-work --core /path/core-tools --sdk /path/build-tools --keystore /private/debug.jks
- The build entrypoint consolidates the executed steps; it has not independently been run end-to-end from a fresh directory.
- Open gates: actual Android install, both Application startup, original UI rendering, floating switch round-trip, Flutter native runtime and SDK behavior. Local runner has no ADB, Android system image or KVM. Do not label this static build as a runtime-confirmed release. Original login, entitlement and security behavior must be preserved; no bypass implemented.
