# Millie and Welaaa initialization trial

The input is the signed 503,515,312-byte four-reader APK identified by the SHA-256 check in rebuild_recovery.py. The launcher, package, original resource table and nested APKs are preserved. AndroidManifest.xml and classes7.dex are replaced. Two small DEX files are added under assets/reader-bootstrap. The signed host contains all required adapter code. The declaration-only Java files used during compilation are excluded from both DEX files.

MillieApplication extends the original ApplicationMain in the guest class loader. It attaches resources to the incoming base Context before calling the original attachBaseContext and checks one ordinary stylesheet through that Context. The application and its original startup checks are retained.

WillaStartupProvider runs in place of the aliased AndroidX startup provider only in the Welaaa process. It retrieves the correct component metadata by its registered name and passes the bundle to the original AppInitializer. The reported registration flag checks the guest initializer map. It does not test job execution.

The bindings target the two exact guest binaries listed in reader_adapters.py. Re-evaluate the adapter declarations and manifest values before changing versions. This trial uses the full APK. Lite packaging has not been exercised.

## Evidence and limits

The recorded Millie task had a Kyobo store base activity and a Millie intro at the top on both launcher attempts. Millie requested HOME and exited with status 1. There was no resumed event. The triggering condition inside the original application remains unknown. Staging three resource tables only confirms discovery of the tables. The new log messages distinguish that step from attaching the resources.

The 5.47.3.0 XAPK includes base, ARM64, en and mdpi. All four signed files match the nested bytes. The separate base also matches. The ko and xxhdpi parts described in the earlier phone audit were not included in this build. The ordinary DEX scan finds ApplicationMain but neither IntroActivity nor MainTabActivity. This does not establish that the installed original lacks these activities at runtime.

The embedded Welaaa matches 3.9.107. Separate 3.9.110 has the same signing certificate but different code. Both contain WelaaaApplication, SplashActivity and MainActivity in classes2.dex, and six ARM64 libraries. Three absent test-only activities belong to AndroidX instrumentation. There is no device runtime verdict for Welaaa.

## Build

Use Python 3.11+, JDK 17, Android platform 35 and build tools 35.0.0. Use a private test keystore and set READER_KS_PASSWORD in the environment. A different signing key prevents an in-place update. Use an isolated test device or profile with no conflicting package. Do not delete existing user data for this test.

```sh
python3 full-module-trial/rebuild_recovery.py "$TRIAL_APK" "$OUTPUT_APK" "$ANDROID_HOME/platforms/android-35/android.jar" "$ANDROID_HOME/build-tools/35.0.0" "$READER_KEYSTORE"
```

## Artifact inspection

Run with Androguard 4.1.3 after the full build.

```sh
python3 full-module-trial/verify_startup.py "$OUTPUT_APK"
```

This checks alias ownership, metadata, ABI references and call order against the APK. The original Trial input should fail the check because its adapters are absent.

## Device test on Android 11 or newer

1. Launch the store. Short tap each reader to launch the embedded copy. There is no external app handoff.
2. Check CALLER_TASK against the ReaderGuest resumed task ID. The host and guest should have different IDs. For Millie check MILLIE_BASE_ASSETS readable=true, MILLIE_ATTACH_RETURN and MILLIE_ONCREATE_RETURN before the resumed event. For Welaaa check WILLA_STARTUP_RETURN workManagerRegistered=true and the actual main activity.
3. If the reader exits, reopen the store icon. Verify the store remains usable, then test eBook and the other reader. A successful launch request alone does not establish that a screen resumed.
4. Record actual activity and process exit history. Keep device logs private. Never count a standalone launch as an embedded test.
