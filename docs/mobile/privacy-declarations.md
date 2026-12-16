# Privacy declarations — data inventory, App Privacy, Data safety, privacy manifest

Y-04-T07 · Deliverable Y-04. This page is the **one source** for every privacy answer the stores
ask for. The App Store Connect "App Privacy" answers, the Google Play "Data safety" form and the
app's `PrivacyInfo.xcprivacy` (`ios.privacyManifests` in `mobile/app.config.ts`) are copied from
the tables below; `mobile/src/__tests__/privacy.test.ts` fails when the privacy manifest and the
[data inventory](#1-data-inventory) disagree.

Last reviewed: 2026-12-16, app version 1.0.0 (Expo SDK 58). **Re-check before every store
submission** (store checklist rows A12, A14, A15, A16, G3) and whenever a change adds an endpoint
that sends new kinds of data, a native module, an SDK or a permission. An OTA update may never
change any answer on this page (ADR-0025).

Status: prepared by the delivery team · **review by the project lead: pending** (record the date
and name in the release log; the consoles are filled only after that review).

## 1. Data inventory

What leaves the phone, where it goes and why. "Linked" = tied to the person's Numo9 account.
Nothing is used for advertising or tracking; nothing is sold; there is no advertising SDK and no
App Tracking Transparency prompt.

| # | Data | Sent by (code) | Recipient | Purpose | Linked | Optional? |
| --- | --- | --- | --- | --- | --- | --- |
| D1 | Email address (sign-in name) and password | `src/auth` — `POST /oauth/token/` | Numo9 API (Canada) | Sign-in (the password is never stored on the phone or in telemetry) | yes | required |
| D2 | Organisation financial records the person creates or acts on: invoices, bills, expense claims, bank transactions, contacts (customers and suppliers), approvals, payment links | `src/features/*` — `/api/v1/o/{org}/…` (every write in `src/api/endpoints.manifest.json`) | Numo9 API | The app's purpose — the organisation's accounting | yes | required to use those features |
| D3 | Employee self-service: leave requests, expense claims, timesheets; pay stubs, T4 slips and profile are **read only** in the app (no SIN: the API never sends it to the app, `ProfileScreen` drops any SIN-like field) | `/api/v1/me/employee/…` | Numo9 API | Payroll / HR self-service for the person's employer | yes | required to use those features |
| D4 | Photos of receipts and bills; PDFs and images imported from Files or other apps | `src/features/capture` — upload sessions, `/o/{org}/files/attachments`, `/o/{org}/me/uploads` | Numo9 API → document storage | Receipt capture | yes | optional (only when the person captures or imports) |
| D5 | Installation id, platform, device model, OS version, app version, Expo push token | `src/auth/device.ts` — `POST /api/v1/mobile/devices`; `src/push/push.ts` | Numo9 API; Expo push service → APNs / FCM (service providers, token + notification only) | Signed-in devices list, remote sign-out, push notifications | yes | push token optional (permission) |
| D6 | Notification and language preferences | `PATCH /api/v1/mobile/preferences`, `/o/{org}/notifications/preferences` | Numo9 API | Settings | yes | optional |
| D7 | Crash reports: exception type and stack trace, scrubbed breadcrumbs (screen names, taps on named controls, API path without query string, status codes), release, OS, device model | `src/telemetry` (Sentry, `beforeSend` / `beforeBreadcrumb` scrub: amounts, emails, phones, SIN, bank / card numbers, postal codes, tokens, names of the signed-in person) | Sentry (service provider) | Find and fix crashes | yes — SHA-256 of the user id only | required (no opt-out today) |
| D8 | Performance traces: screen load and API request durations (20 % of production sessions), session start / crash-free state | `src/telemetry` (`tracesSampleRate`, `enableAutoSessionTracking`) | Sentry | App performance, release health | yes — hashed id | required |
| D9 | Update check: runtime version, platform, EAS installation id, current update id | `expo-updates` (built in) | Expo EAS Update (service provider) | Over-the-air fixes (ADR-0025) | no (random id, not tied to the account) | required |

**Not collected:** location (no location permission), contacts / address book, microphone or audio
(`microphonePermission: false`, Android `RECORD_AUDIO` removed), calendar, health data, browsing or
search history outside the app, advertising id, IP address in telemetry (`sendDefaultPii: false`;
also switch on _Prevent storing of IP addresses_ in the Sentry project — console action), screenshots
or view hierarchy (`attachScreenshot` / `attachViewHierarchy` false), session replay (0 %).

**Considered and not declared:** leave requests carry a leave _type_ (e.g. "Sick leave") but no
medical information, so no Health data is declared; amounts and names typed into invoices belong to
the organisation's customers and suppliers — declared as financial info / other user content, not
as the person's own contact info. Revisit if a feature adds a medical note or attachment to leave.

**Encryption:** all traffic is HTTPS (TLS 1.2+). On the phone, the query cache and send queue are
AES-256 encrypted (MMKV, key in the Keychain / Keystore) and tokens are kept in the Keychain /
Keystore. Export compliance: `ITSAppUsesNonExemptEncryption = false` (`ios.config.usesNonExemptEncryption`).
⚠️ Project lead to confirm: MMKV's AES is a standard algorithm used only to protect the person's own
data on the device (mass-market exemption); if counsel decides otherwise, App Store Connect asks for
the annual self-classification report instead.

**Retention and deletion:** account deletion request in the app (Settings › Delete my account,
Y-04-T08) and on the web; Sentry events are kept 90 days (Sentry plan default — confirm in the
console); organisation records follow the accounting retention rules in the web app's privacy policy.

## 2. App Store Connect — App Privacy { #2-app-store-connect--app-privacy }

App Store Connect › the app › App Privacy. **Data collection: "Yes, we collect data from this
app."** For every type below: _Linked to the user's identity_ = **Yes**, _Used for tracking_ = **No**,
purpose = **App Functionality** only (Apple's App Functionality includes "minimize app crashes,
improve scalability and performance"; no Analytics, Product Personalisation, Advertising or Other
purposes).

| App Store Connect category › type | Inventory rows | `PrivacyInfo.xcprivacy` type |
| --- | --- | --- |
| Contact Info › Email Address | D1 | `NSPrivacyCollectedDataTypeEmailAddress` |
| Financial Info › Other Financial Info | D2, D3 | `NSPrivacyCollectedDataTypeOtherFinancialInfo` |
| User Content › Photos or Videos | D4 | `NSPrivacyCollectedDataTypePhotosorVideos` |
| User Content › Other User Content | D2 (contacts, notes), D3 (leave, timesheets), D4 (PDFs) | `NSPrivacyCollectedDataTypeOtherUserContent` |
| Identifiers › User ID | D1, D7 (hashed) | `NSPrivacyCollectedDataTypeUserID` |
| Identifiers › Device ID | D5, D9 | `NSPrivacyCollectedDataTypeDeviceID` |
| Usage Data › Product Interaction | D7 (breadcrumbs: screens, taps) | `NSPrivacyCollectedDataTypeProductInteraction` |
| Diagnostics › Crash Data | D7 | `NSPrivacyCollectedDataTypeCrashData` |
| Diagnostics › Performance Data | D8 | `NSPrivacyCollectedDataTypePerformanceData` |
| Diagnostics › Other Diagnostic Data | D5 (model, OS), D7 | `NSPrivacyCollectedDataTypeOtherDiagnosticData` |

Every other category (Health & Fitness, Financial Info › Payment Info / Credit Info, Location,
Sensitive Info, Contacts, Emails or Text Messages, Audio Data, Gameplay, Customer Support, Browsing
History, Search History, Purchases, Advertising Data, Other Usage Data, Surroundings, Body, Other
Data Types): **not collected**. Privacy policy URL: `mobile/store/metadata/*/privacy_url.txt`.

## 3. Google Play — Data safety { #3-google-play--data-safety }

Play Console › App content › Data safety.

**Overview answers**

| Question | Answer |
| --- | --- |
| Does your app collect or share any of the required user data types? | Yes |
| Is all of the user data collected by your app encrypted in transit? | Yes |
| Do you provide a way for users to request that their data is deleted? | Yes — in the app (Settings › Delete my account) and the web deletion page (Y-04-T08, listing URL) |
| Shared with third parties? | No — Sentry, Expo and Google/Apple push are service providers acting for Numo9 (Play's definition excludes them) |
| Independent security review / Families policy | Not claimed / not for children |

**Data types** (all: _Collected_ = yes, _Shared_ = no, _Processed ephemerally_ = no, purpose as listed)

| Play category › type | Inventory | Required or optional | Purposes |
| --- | --- | --- | --- |
| Personal info › Email address | D1 | Required | App functionality, Account management |
| Personal info › User IDs | D1, D7 | Required | App functionality, Account management |
| Financial info › Other financial info | D2, D3 | Required | App functionality |
| Photos and videos › Photos | D4 | Optional | App functionality |
| Files and docs › Files and docs | D4 (imported PDFs / images) | Optional | App functionality |
| App activity › App interactions | D7 breadcrumbs | Required | App functionality, Analytics |
| App activity › Other user-generated content | D2 contacts / notes, D3 leave and timesheets | Required | App functionality |
| App info and performance › Crash logs | D7 | Required | App functionality, Analytics |
| App info and performance › Diagnostics | D5 model / OS, D8 | Required | App functionality, Analytics |
| Device or other IDs › Device or other IDs | D5 installation id and push token, D9 | Required | App functionality, Account management |

Not collected: Location, Personal info › Name / Address / Phone / Race / Political / Sexual
orientation / Other info, Financial info › Payment info / Purchase history / Credit score, Health
and fitness, Messages, Audio, Contacts, Calendar, Web browsing, App activity › Installed apps /
In-app search / Other actions.

## 4. iOS privacy manifest (`PrivacyInfo.xcprivacy`)

Generated at prebuild from `PRIVACY_MANIFEST` in `mobile/app.config.ts`:

- `NSPrivacyTracking` false, no tracking domains.
- `NSPrivacyCollectedDataTypes` — the ten types of [section 2](#2-app-store-connect--app-privacy),
  linked, not tracking, App Functionality.
- `NSPrivacyAccessedAPITypes` — required-reason APIs used by the native code linked into the app.
  `node mobile/scripts/privacy-scan.mjs` lists, for every native module, the reasons in its own
  manifest and the APIs its iOS sources call, and fails when `app.config.ts` misses one (run on
  2026-12-16):

| Category | Reasons declared | Used by |
| --- | --- | --- |
| UserDefaults | `CA92.1` (the app's own defaults) | React Native, expo-constants, expo-localization, expo-notifications, expo-system-ui, expo-task-manager, expo-eas-client, expo-updates, expo-sharing |
| FileTimestamp | `C617.1` (app container), `0A2A.1` (third-party SDK wrapper), `3B52.1` (files the person picked) | React Native, expo-application, expo-file-system, expo-document-picker, expo-sharing |
| SystemBootTime | `35F9.1` (elapsed time between events) | React Native, expo-device |
| DiskSpace | `E174.1` (enough space before writing), `85F4.1` (expo-file-system's storage API) | expo-file-system |
| ActiveKeyboards | — (not used) | — |

Pods that come from CocoaPods and not from `node_modules` (Sentry Cocoa, MMKVCore) ship their own
manifests; React Native's privacy-manifest aggregation merges every pod's reasons into the app's
file at `pod install` (EAS build log: "[Privacy Manifest Aggregation]"). After the first EAS iOS
build, open the archive's `PrivacyInfo.xcprivacy` (or Xcode › Organizer › _Generate Privacy Report_)
and check it lists no category missing from the table above; add any new one here and in
`app.config.ts`.

## 5. Permission texts (EN / FR) { #5-permission-texts-en--fr }

iOS shows the app's purpose text in the system prompt. The English text is the Info.plist default;
both languages are `InfoPlist.strings` generated by prebuild from `mobile/locales/ios/{en,fr}.json`
(`locales` in `app.config.ts`, `CFBundleLocalizations` = en, fr). Android has no purpose strings
in its permission dialogs: the app explains the permission on its own screen before asking
(capture's "Allow camera" screen, the push prompt after a first approval or capture —
`requestPushPermissionAfter`), translated through the app's catalogues; the Android notification
channel name is translated by the app as well.

| Permission | iOS key | English | French (fr-CA) | Android |
| --- | --- | --- | --- | --- |
| Camera | `NSCameraUsageDescription` | Numo9 uses the camera to photograph receipts and bills for your organisation. | Numo9 utilise l’appareil photo pour photographier les reçus et les factures fournisseurs de votre organisation. | `CAMERA` — in-app explanation first |
| Photo library | `NSPhotoLibraryUsageDescription` | Numo9 opens your photos when you choose a picture of a receipt or bill to upload. | Numo9 ouvre vos photos lorsque vous choisissez l’image d’un reçu ou d’une facture fournisseur à téléverser. | System photo picker — no permission (no `READ_MEDIA_IMAGES`) |
| Face ID | `NSFaceIDUsageDescription` | Numo9 uses Face ID to unlock the app instead of your password. | Numo9 utilise Face ID pour déverrouiller l’application au lieu de votre mot de passe. | `USE_BIOMETRIC` — no prompt text |
| Notifications | — (iOS has no purpose string for notifications) | Asked after the first approval or capture, never at launch | idem | `POST_NOTIFICATIONS` (Android 13+), same moment |
| Microphone | **none** — `microphonePermission: false` (expo-camera, expo-image-picker), `recordAudioAndroid: false`, Android `RECORD_AUDIO` blocked | — | — | removed |

Verification (2026-12-16): `pnpm exec expo config --type introspect` and `expo prebuild --no-install`
into a scratch copy: Info.plist has the three purpose strings and **no** `NSMicrophoneUsageDescription`;
`en.lproj` / `fr.lproj/InfoPlist.strings` hold the texts above; `PrivacyInfo.xcprivacy` matches
section 4; `ITSAppUsesNonExemptEncryption` false; Android manifest has `RECORD_AUDIO` and
`SYSTEM_ALERT_WINDOW` removed. Native folders are not committed (managed workflow).
