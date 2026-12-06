# Trip.com + NAVER Maps independent integration QA
Trip.com is the base application. Original inputs: 8.61.2 / 6.13.1.2. 
Static inventory: 51 DEX, 261389 classes, 7344 overlapping class descriptors, 152395 resource identities and 3087474 configuration entries.
Resource candidate generated separately; Android resource runtime not tested. Three nonidentical shared native library names must be resolved without overwriting either original implementation. Manifest, application startup, JNI and runtime navigation are not verified. No login, signature or protection bypass is authorized.
Build-only CI accepts the six exact SHA-256 inputs from an existing authorized private artifact; no source binaries or temporary access URLs are committed. Automatic push runs Python syntax check only. Manual linking is blocked until inputs are accessible. No APK is produced by this stage.
