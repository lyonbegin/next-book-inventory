# Millie and Welaaa startup recovery trial

The input is the signed 503,515,312-byte four-reader APK identified by the SHA-256 check in rebuild_recovery.py. The launcher, package, original resource table and nested APKs are preserved. Only AndroidManifest.xml and classes7.dex are replaced before signing.

## Evidence and limits

The recorded Millie task had a Kyobo store base activity and a Millie intro at the top on both launcher attempts. Millie requested HOME and exited with status 1. There was no resumed event. The triggering condition inside the original application remains unknown. Staging three resource tables only confirms discovery of the tables. The new log messages distinguish that step from attaching the resources.

The 5.47.3.0 XAPK includes base, ARM64, en and mdpi. All four signed files match the nested bytes. The separate base also matches. The ko and xxhdpi parts described in the earlier phone audit were not included in this build. The ordinary DEX scan finds ApplicationMain but neither IntroActivity nor MainTabActivity. This does not establish that the installed original lacks these activities at runtime.

The embedded Welaaa matches 3.9.107. Separate 3.9.110 has the same signing certificate but different code. Both contain WelaaaApplication, SplashActivity and MainActivity in classes2.dex, and six ARM64 libraries. Three absent test-only activities belong to AndroidX instrumentation. There is no device runtime verdict for Welaaa.

## Build

Use Python 3.11+, JDK 17, Android platform 35 and build tools 35.0.0. Use a private test keystore and set READER_KS_PASSWORD in the environment. A different signing key prevents an in-place update. Use an isolated test device or profile with no conflicting package. Do not delete existing user data for this test.

```sh
python3 full-module-trial/rebuild_recovery.py "$TRIAL_APK" "$OUTPUT_APK" "$ANDROID_HOME/platforms/android-35/android.jar" "$ANDROID_HOME/build-tools/35.0.0" "$READER_KEYSTORE"
```

## Device test on Android 11 or newer

1. Launch the store. Short tap each reader to launch the embedded copy. Long press explicitly opens the corresponding installed application for a baseline comparison.
2. Check CALLER_TASK against the ReaderGuest resumed task ID. The host and guest should have different IDs. Check application begin, application constructed, application bound, provider begin and resources attached in order of occurrence.
3. If the reader exits, reopen the store icon. Verify the store remains usable, then test eBook and the other reader. A successful launch request alone does not establish that a screen resumed.
4. Record actual activity and process exit history. Keep device logs private. Never count a standalone launch as an embedded test.
