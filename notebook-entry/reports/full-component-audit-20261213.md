# Notebook module integration — component inventory and regression gates
2026-12-13 KST. Static analysis only; no account credentials, tokens, or authentication overrides.
## Evidence
- Integrated build: commit 00782df22281f1490acb68188aa41feff926e041, run 49069523207, artifact 16656809708.
- Final integrated manifest: build evidence artifact 16657398125; host package com.kyobo.ebook.common.b2c.
- Notebook module manifest: standalone artifact 16634155591 (manifest unchanged from original).
- Resource-only rollback: run 49073392336, artifact 16658269373. All original DEX, native libraries and manifest payloads preserved.
- Integrated actual Sign In observation: run 49074154049, artifact 16658504964. Android account creation request observed, but Google Play services absent; authentication and subsequent functionality not verified.
## Component counts
| Type | Original | Dedicated Notebook | Name overlap/default host | Missing |
|---|---:|---:|---:|---:|
| activity | 16 | 1 | 5 | 10 |
| service | 18 | 1 | 8 | 9 |
| receiver | 20 | 0 | 5 | 15 |
| provider | 8 | 0 | 2 | 6 |
| Total | 62 | 2 | 20 | 40 |
A name overlap does not establish equivalent implementation. Missing is absence in the installed host manifest, not absence of DEX bytes.
## All components
| Type | Class name | Registered route | Assessment |
|---|---|---|---|
| activity | `com.android.billingclient.api.ProxyBillingActivity` | default host | host overlap; needs compatibility proof |
| activity | `com.android.billingclient.api.ProxyBillingActivityV2` | default host | host overlap; needs compatibility proof |
| activity | `com.google.android.apps.labs.language.tailwind.MainActivityDev` | :notebook | dedicated entry |
| activity | `com.google.android.apps.labs.language.tailwind.share.ShareIntentHandlerActivity` | not registered | missing registration; feature unverified |
| activity | `com.google.android.flutter.plugins.googleone.GoogleOneFlowActivity` | not registered | missing registration; feature unverified |
| activity | `com.google.android.flutter.plugins.projector.FileActionActivity` | not registered | missing registration; feature unverified |
| activity | `com.google.android.gms.auth.api.signin.internal.SignInHubActivity` | default host | host overlap; needs compatibility proof |
| activity | `com.google.android.gms.common.api.GoogleApiActivity` | default host | host overlap; needs compatibility proof |
| activity | `com.google.android.libraries.accountlinking.activity.AccountLinkingActivity` | not registered | missing registration; feature unverified |
| activity | `com.google.android.libraries.families.FamilyActivity` | not registered | missing registration; feature unverified |
| activity | `com.google.android.libraries.notifications.entrypoints.systemtray.SystemTrayActivity` | not registered | missing registration; feature unverified |
| activity | `com.google.android.libraries.sharing.sharekit.activity.ShareKitActivity` | not registered | missing registration; feature unverified |
| activity | `com.google.android.libraries.surveys.internal.view.SurveyActivity` | not registered | missing registration; feature unverified |
| activity | `com.google.android.play.core.common.PlayCoreDialogWrapperActivity` | default host | host overlap; needs compatibility proof |
| activity | `com.google.android.play.core.missingsplits.PlayCoreMissingSplitsActivity` | not registered | missing registration; feature unverified |
| activity | `io.flutter.plugins.urllauncher.WebViewActivity` | not registered | missing registration; feature unverified |
| service | `android.net.http.MetaDataHolder` | not registered | missing registration; feature unverified |
| service | `androidx.room.MultiInstanceInvalidationService` | default host | host overlap; needs compatibility proof |
| service | `androidx.work.impl.background.systemjob.SystemJobService` | default host | host overlap; needs compatibility proof |
| service | `androidx.work.impl.foreground.SystemForegroundService` | default host | host overlap; needs compatibility proof |
| service | `com.google.android.apps.labs.language.tailwind.plugins.audiorecordutil.AudioRecordUtilPlugin$ForegroundService` | not registered | missing registration; feature unverified |
| service | `com.google.android.build.data.PropertiesServiceHolder` | not registered | missing registration; feature unverified |
| service | `com.google.android.gms.auth.api.signin.RevocationBoundService` | default host | host overlap; needs compatibility proof |
| service | `com.google.android.gms.measurement.AppMeasurementJobService` | default host | host overlap; needs compatibility proof |
| service | `com.google.android.gms.measurement.AppMeasurementService` | default host | host overlap; needs compatibility proof |
| service | `com.google.android.gms.metadata.ModuleDependencies` | not registered | missing registration; feature unverified |
| service | `com.google.android.libraries.notifications.entrypoints.scheduled.ScheduledTaskService` | not registered | missing registration; feature unverified |
| service | `com.google.android.libraries.notifications.platform.entrypoints.firebase.FirebaseMessagingServiceImpl` | not registered | missing registration; feature unverified |
| service | `com.google.android.libraries.notifications.platform.executor.impl.GnpExecutorApiService` | not registered | missing registration; feature unverified |
| service | `com.google.android.libraries.phenotype.registration.PhenotypeMetadataHolderService` | not registered | missing registration; feature unverified |
| service | `com.google.firebase.components.ComponentDiscoveryService` | default host | host overlap; needs compatibility proof |
| service | `com.google.firebase.messaging.FirebaseMessagingService` | default host | host overlap; needs compatibility proof |
| service | `com.ryanheise.audioservice.AudioService` | :notebook | dedicated entry |
| service | `labs.language.tailwind.mobile.plugins.audio_stream.android.AudioStreamPlugin$ForegroundService` | not registered | missing registration; feature unverified |
| receiver | `androidx.work.impl.background.systemalarm.RescheduleReceiver` | default host | host overlap; needs compatibility proof |
| receiver | `androidx.work.impl.diagnostics.DiagnosticsReceiver` | default host | host overlap; needs compatibility proof |
| receiver | `androidx.work.impl.utils.ForceStopRunnable$BroadcastReceiver` | default host | host overlap; needs compatibility proof |
| receiver | `com.google.android.gms.measurement.AppMeasurementReceiver` | default host | host overlap; needs compatibility proof |
| receiver | `com.google.android.libraries.notifications.entrypoints.blockstatechanged.BlockStateChangedReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.notifications.entrypoints.systemtray.SystemTrayBroadcastReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.notifications.platform.entrypoints.accountchanged.AccountChangedReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.notifications.platform.entrypoints.localechanged.LocaleChangedReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.notifications.platform.entrypoints.push.PushReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.notifications.platform.entrypoints.restart.RestartReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.notifications.platform.entrypoints.timezonechanged.TimezoneChangedReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.notifications.platform.entrypoints.update.UpdateReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.performance.primes.transmitter.LifeboatReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.phenotype.client.stable.AccountRemovedBroadcastReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.phenotype.client.stable.PhenotypeUpdateBackgroundBroadcastReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.sharing.seamless.chooser.ChooserResultReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.android.libraries.sharing.sharekit.engine.sharesheet.NativeShareCompleteBroadcastReceiver` | not registered | missing registration; feature unverified |
| receiver | `com.google.firebase.iid.FirebaseInstanceIdReceiver` | default host | host overlap; needs compatibility proof |
| receiver | `com.ryanheise.audioservice.MediaButtonReceiver` | not registered | missing registration; feature unverified |
| receiver | `dev.fluttercommunity.plus.share.SharePlusPendingIntent` | not registered | missing registration; feature unverified |
| provider | `androidx.core.content.FileProvider` | default host | host overlap; needs compatibility proof |
| provider | `androidx.lifecycle.ProcessLifecycleOwnerInitializer` | not registered | missing registration; feature unverified |
| provider | `androidx.startup.InitializationProvider` | default host | host overlap; needs compatibility proof |
| provider | `com.google.android.flutter.plugins.projector.ProjectorFileProvider` | not registered | missing registration; feature unverified |
| provider | `com.google.android.libraries.notifications.platform.media.GnpFileProvider` | not registered | missing registration; feature unverified |
| provider | `com.google.android.libraries.sharing.sharekit.provider.ShareKitContentProvider` | not registered | missing registration; feature unverified |
| provider | `dev.fluttercommunity.plus.share.ShareFileProvider` | not registered | missing registration; feature unverified |
| provider | `io.flutter.plugins.imagepicker.ImagePickerFileProvider` | not registered | missing registration; feature unverified |
## Application and initialization
- Host uses ModuleActivityFactory. Notebook ApplicationDev is selected in the :notebook process, not installed as its own application. Only MainActivityDev and AudioService have explicit module routing.
- Module resources and DEX class loader are separate, but PackageManager identity, UID and signing identity remain the installed host. Application-wide configuration and component registrations are not fully isolated.
- Notebook original application-level metadata: 26; name overlaps: 5; missing: 21. Metadata cannot simply be copied: Play provenance, account, subscriptions and other provider controls must remain bound to the legitimate registered app.
- Original requested permissions: 15; name overlaps: 8; missing: 7. A declaration is not proof of grant. Do not add restricted privileges blindly.
## Functional regression gates
- [ ] Application initialization and process lifecycle
- [ ] Authentication launch and result in correct registered app
- [ ] Notebook list/create/read/save and server connection
- [ ] File import/share/export and URI permission handling
- [ ] Audio recording/playback and foreground service
- [ ] Push notifications and account change handling
- [ ] Work scheduling and lifecycle providers
- [ ] Existing Kyobo store and ebook login, operations, switching
## Required architecture
Keep each service’s genuine installed package and signing/certified OAuth identity separate; use a unified entry/switching surface that opens the legitimate installed apps or supported vendor integrations. Do not register another app’s protected OAuth redirect, copy restricted privileges, modify authentication checks, or forward tokens between apps. Full in-process merge is not validated and would require authorized vendor-side identity/configuration support.
