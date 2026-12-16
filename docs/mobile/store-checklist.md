# Store-review pre-flight checklist

Y-04-T14 · Deliverable Y-04. Run before **every** submission to App Review and Google Play
(first release, updates, and any metadata-only change). Each row names the rule, what we do and
the evidence in the repository or the console. A row is ticked only when its evidence exists for
the build being submitted; the release cannot be submitted (Y-04-T22) with an unticked row
unless the project lead accepts the risk in writing in the release log.

Legend: ✅ evidence in the repository today · ⏳ waiting for the task named · ⚠️ finding to fix
before submission.

Last reviewed: 2026-12-16 (initial checklist, before the first beta). Guideline numbers are those
of the App Review Guidelines and Google Play Developer Program Policies in force on that date;
re-check the numbering against the [store policy watch](release-runbook.md#store-policy-watch)
before each submission.

## Apple App Review

| # | Guideline | What we do | Evidence | Status |
|---|---|---|---|---|
| A1 | 2.1 App completeness — a reviewer can sign in and use every feature | Demo organisation with owner + employee reviewers, refreshed before each submission; no 2FA for the reviewer account (or the code given in the notes); review notes explain roles and the role switcher | `mobile/scripts/seed-review-account --compose` → `manage.py seed_review_account` (`numo9/demo/review.py`; credentials from the encrypted secrets, never committed); idempotent: same organisation, data reset to the seed, accounts refreshed — `backend/tests/test_review_account.py` (2026-12-16); notes text `mobile/store/review-notes.md` → App Store Connect › App Review Information | ✅ script + notes (Y-04-T09) · ⏳ reviewer sign-in checked on the build submitted |
| A2 | 2.1 — no crashes, no placeholder content, backend live | Beta crash-free ≥ 99 %; staging and production reachable during review; no "lorem" or test data in the build | Release-health dashboard and alert `NUMO9MobileCrashFreeLow` ([alerts RB-28](../operations/alerts.md#rb-28)); Play pre-launch report (Y-04-T19) | ⏳ Y-04-T19, T24 live |
| A3 | 2.3.1 Accurate metadata — no hidden or undocumented features | Every listing claim maps to a delivered task | [Store listing copy — claims table](store-listing.md#every-claim-and-the-task-that-delivers-it) | ✅ (re-check per build) |
| A4 | 2.3.3 Screenshots show the app in use | Maestro/snapshot capture on Canadian demo data, EN + FR sets | Y-04-T11 output in `mobile/store/screenshots/` | ⏳ Y-04-T11 |
| A5 | 2.3.7 Name, subtitle, keywords — no stuffing, no other apps' names, keywords ≤ 100 | Builder refuses repeats, the app's own name and over-limit text | `python3 mobile/store/build_metadata.py --check` · `mobile/store/tests/test_build_metadata.py` | ✅ |
| A6 | 2.3.10 No other platforms in metadata | Platform phrases filled per store; builder refuses "Android / Google Play" in App Store text | `mobile/store/build_metadata.py` (`NOT_ON_APP_STORE`) · test `test_other_platform_names_are_refused` | ✅ |
| A7 | 2.5.2 Downloaded code — OTA never changes purpose or native behaviour | JS/asset-only updates, runtime version = app version | [ADR-0025](../adr/0025-mobile-ota-update-policy.md) · `mobile/app.config.ts` `runtimeVersion` · [OTA checklist](release-runbook.md#ota-updates) | ✅ policy · ⏳ Y-04-T18 drill |
| A8 | 3.1.1 / 3.1.3 No in-app sale of subscriptions; no button, link or call to action to buy elsewhere | Subscription screen is read-only status (package, products, renewal, trial days, grace / read-only state, founding badge); **no link or button to the web billing page in either store build** — only the plain text "Your subscription is managed by your organisation's owner on the Numo9 website."; the "What's in my package" matrix is informational (no prices, no buy); listing says "nothing to buy in the app"; Numo9 is sold to organisations for their people (3.1.3(c) enterprise services) | `mobile/store/listing/*.json` (`GOOD TO KNOW`); `mobile/src/features/subscription/SubscriptionScreen.tsx` + `mobile/src/features/subscription/__tests__/subscription.test.tsx` (Y-02-T36, 2026-12-16: no buy / upgrade / pricing text, no link role, pressing every button opens no browser or URL, the source imports no browser, `Linking` or billing URL); `GatedCard` / `GatedScreen` / `QueryErrorView` (every 402, both platforms) render no web link, button or call to action — they name the product and say "Ask your organisation's owner to add it." / read-only: "Ask your organisation's owner to update the subscription." (Y-02-T45, 2026-12-16: `src/ui/__tests__/feedback.test.tsx`, `src/errors/__tests__/errors.test.tsx`, `src/entitlements/__tests__/payroll-gating.test.tsx` assert no button / link role and no packages text; the read-only / grace / demo banner `src/features/shell/__tests__/orgState.test.tsx` has no button or link either) | ✅ subscription screen (Y-02-T36) · ✅ refusal UI and banner (Y-02-T45, finding 4 closed) |

| A7 | 2.5.2 Downloaded code — OTA never changes purpose or native behaviour | JS/asset-only updates, runtime version = app version | [ADR-0025](../adr/0025-mobile-ota-update-policy.md) · `mobile/app.config.ts` `runtimeVersion` · [OTA checklist](release-runbook.md#ota-updates) · `mobile/scripts/ota.mjs` refuses a production publish when the native fingerprint changed (Y-04-T18, `scripts/__tests__/ota.test.ts`) | ✅ policy + guard · ⏳ Y-04-T18 staging drill |
| A8 | 3.1.1 / 3.1.3 No in-app sale of subscriptions; no button, link or call to action to buy elsewhere | Subscription screen is read-only status (package, products, renewal, trial days, grace / read-only state, founding badge); **no link or button to the web billing page in either store build** — only the plain text "Your subscription is managed by your organisation's owner on the Numo9 website."; the "What's in my package" matrix is informational (no prices, no buy); listing says "nothing to buy in the app"; Numo9 is sold to organisations for their people (3.1.3(c) enterprise services) | `mobile/store/listing/*.json` (`GOOD TO KNOW`); `mobile/src/features/subscription/SubscriptionScreen.tsx` + `mobile/src/features/subscription/__tests__/subscription.test.tsx` (Y-02-T36, 2026-12-16: no buy / upgrade / pricing text, no link role, pressing every button opens no browser or URL, the source imports no browser, `Linking` or billing URL); `GatedCard` without `webUrl` renders no web link (Y-02-T35…T41 screens) | ✅ subscription screen (Y-02-T36) · ⚠️ shared refusal UI still links to the web packages page — finding 4 |
| A9 | 4.2 Minimum functionality — more than a website | Native screens (Expo Router), camera capture with on-device crop and compression, biometric unlock, push, send queue; one role-aware app | [ADR-0023](../adr/0023-one-role-aware-mobile-app.md); Y-01 / Y-02 / Y-03 tests | ⏳ Y-02, Y-03 |
| A10 | 4.8 Login services | Numo9's own accounts only (no third-party social login), so Sign in with Apple is not required | Y-01-T16 login | ✅ by design |
| A11 | 5.1.1(i) Privacy policy linked in App Store Connect and in the app | `privacy_url.txt` EN/FR; Settings › Privacy policy | `mobile/store/metadata/*/privacy_url.txt`; Y-02-T44 | ✅ metadata · ⏳ Y-02-T44 · client confirms URL |
| A12 | 5.1.1(ii) Permission purpose strings explain the use, EN and FR | Camera ("photograph receipts and bills"), photos (import a receipt), Face ID (unlock), notifications asked at a meaningful moment | Y-04-T07 (`expo-camera`, `expo-image-picker`, `expo-local-authentication` plugin strings + `InfoPlist.strings` fr) | ⚠️ prebuild today shows the libraries' generic strings ("Allow Numo9 to access your camera") and an unused **microphone** string — Y-04-T07 sets purpose strings and `microphonePermission: false` |
| A13 | 5.1.1(v) Account deletion from inside the app | Settings › Delete my account (More › Settings, and the organisation sheet › Settings for employees): what happens (support confirms, deletes the account and personal information within 30 days; records an organisation must keep by law stay with it), optional reason, confirm → `POST /api/v1/support/account-deletion` = a support ticket (kind `account_deletion`, GitHub label `account-deletion`) + a confirmation email in the person's language; an open request is shown instead of the form; same flow on the web at `/account/delete` | `backend/tests/test_support_account_deletion.py` (ticket + email, once per open request, bearer token, French email); `mobile/src/features/settings/__tests__/settings.test.tsx` (request sent, number + email shown, open request, offline); `frontend/src/profile/DeleteAccountScreen.test.tsx` (web page) — Y-02-T44 / Y-04-T08, 2026-12-16. Review notes: "Settings › Delete my account" | ✅ app + backend · ⏳ web page test not run in the agent environment (frontend dependencies not installed) |

| A12 | 5.1.1(ii) Permission purpose strings explain the use, EN and FR | Camera ("photograph receipts and bills"), photos (import a receipt), Face ID (unlock), notifications asked at a meaningful moment; no microphone | `mobile/locales/ios/{en,fr}.json` → `en.lproj` / `fr.lproj/InfoPlist.strings` (`locales`, `CFBundleLocalizations` in `app.config.ts`); `microphonePermission: false`, `recordAudioAndroid: false`; [permission texts](privacy-declarations.md#5-permission-texts-en--fr) · `src/__tests__/privacy.test.ts` · introspect + scratch prebuild 2026-12-16: three purpose strings, no `NSMicrophoneUsageDescription` | ✅ (Y-04-T07) · ⏳ project lead review |
| A13 | 5.1.1(v) Account deletion from inside the app | Settings › Delete my account request flow; same flow on the web | Y-02-T44, Y-04-T08 | ⏳ Y-04-T08 |
| A14 | 5.1.1 Data minimisation — no unrelated personal data required to use the app | Sign in with an existing Numo9 account only; no contacts, location or tracking permissions | `mobile/app.config.ts`; prebuild Info.plist review | ✅ (re-check per build) |
| A15 | 5.1.2 Data use and sharing — no tracking, labels match reality | No advertising or cross-app tracking (no ATT prompt); App Privacy answers match the telemetry inventory; Sentry scrubs PII | [Privacy declarations](privacy-declarations.md) (data inventory D1–D9, App Privacy table); `PrivacyInfo.xcprivacy` from `ios.privacyManifests` (required-reason APIs checked by `node mobile/scripts/privacy-scan.mjs`; collected types = the document's, `src/__tests__/privacy.test.ts`) | ✅ repository (Y-04-T07) · ⏳ project lead review, answers entered in App Store Connect, aggregated manifest checked on the first EAS iOS build |
| A16 | Export compliance | Standard HTTPS / OS cryptography and standard AES (MMKV cache) only → `ITSAppUsesNonExemptEncryption = false` | `ios.config.usesNonExemptEncryption: false` in `app.config.ts` (prebuild Info.plist 2026-12-16) | ✅ (Y-04-T07) · ⏳ project lead confirms the MMKV AES note in [privacy declarations](privacy-declarations.md#1-data-inventory) |
| A17 | Production submission authorised | Project lead approves the `store-production` environment gate | `.github/workflows/mobile-release.yml` (`promote` job, environment `store-production`) | ✅ pipeline · ⏳ first approval |

## Google Play

| # | Policy | What we do | Evidence | Status |
|---|---|---|---|---|
| G1 | Permissions — only what a feature needs | Camera, internet, biometric, vibrate, notifications; legacy storage only up to API 32; **no microphone, no draw-over-other-apps** | `mobile/app.config.ts` `android.blockedPermissions` · `src/__tests__/app-config.test.ts` · prebuild manifest (2026-12-16: RECORD_AUDIO and SYSTEM_ALERT_WINDOW marked `tools:node="remove"`) | ✅ |
| G2 | Photo and video permissions policy | Receipts imported through the system photo picker (`expo-image-picker`); no `READ_MEDIA_IMAGES` / `READ_MEDIA_VIDEO` | prebuild manifest has neither; re-check after Y-02-T29…T31 | ✅ today · ⏳ re-check |
| G3 | Data safety form matches the app | Data collected: account info, financial info (the user's own organisation records), photos (receipts), app activity / diagnostics (Sentry, no PII); encrypted in transit; deletion request available | Y-04-T07 data inventory; Y-04-T08 | ⏳ Y-04-T07 |
| G4 | Account deletion URL in the listing and in-app request | Web page `https://app.numo9.ca/account/delete` (sign in, then the same request as the app: ticket + email) + the in-app flow (A13). The URL is in `mobile/store/listing/*.json` `urls.accountDeletion` → `metadata/android/<locale>/account_deletion_url.txt` (not uploaded by supply: enter it in Play Console › App content › Data deletion) | `mobile/store/tests/test_build_metadata.py::test_play_account_deletion_url`; A13 evidence | ✅ repository · ❌ Play Console entry (console access) |

| G3 | Data safety form matches the app | Data collected: account info, financial info (the user's own organisation records), photos (receipts), app activity / diagnostics (Sentry, no PII); encrypted in transit; deletion request available | [Privacy declarations › Data safety](privacy-declarations.md#3-google-play--data-safety) (Y-04-T07); deletion Y-04-T08 | ✅ answers prepared · ⏳ project lead review, entered in Play Console, Y-04-T08 |
| G4 | Account deletion URL in the listing and in-app request | Web page to request deletion + in-app flow | Y-04-T08 | ⏳ Y-04-T08 |
| G5 | Target API level | `targetSdk` 36 (Expo SDK 58 / React Native 0.88 defaults); Play requires new apps and updates to target the level set by its yearly deadline (31 August) — confirm the current level in the Play Console before submitting | `mobile/node_modules/react-native/gradle/libs.versions.toml` (targetSdk 36); [yearly target-API update](release-runbook.md#yearly-target-api-update) | ✅ (verify each submission) |
| G6 | Financial features declaration (Play Console › App content) | Numo9 is business accounting and payroll software for an organisation's own records; it does **not** offer personal loans, credit, trading, crypto or money transmission. Loan screens show the organisation's own loans (read-only) | Declaration answers recorded in the release log; client confirms | ⏳ client confirmation, Y-04-T13 |
| G7 | Payments policy — no digital-goods sale outside Play Billing, no steering | Same as A8: no purchase, upgrade or billing link in the app — the Android build gets the same plain text, no link (Play's payments policy allows no steering link for this case either) | Y-02-T36 (`subscription.test.tsx`, same assertions on the shared screen code for both platforms); Y-02-T45 (refusal UI, same code on both platforms — see A8) | ✅ subscription screen · ✅ refusal UI (finding 4 closed) |
| G8 | App access — reviewer credentials | Demo owner + employee logins in Play Console › App content › App access | Y-04-T09 | ⏳ Y-04-T09 |

| G7 | Payments policy — no digital-goods sale outside Play Billing, no steering | Same as A8: no purchase, upgrade or billing link in the app — the Android build gets the same plain text, no link (Play's payments policy allows no steering link for this case either) | Y-02-T36 (`subscription.test.tsx`, same assertions on the shared screen code for both platforms) | ✅ subscription screen · ⚠️ finding 4 |
| G8 | App access — reviewer credentials | Demo owner + employee logins in Play Console › App content › App access | `mobile/scripts/seed-review-account`, `mobile/store/review-notes.md` (Y-04-T09) | ✅ script + notes · ⏳ credentials entered in Play Console, checked on the build submitted |
| G9 | Content rating (IARC), target audience 18+, ads declaration "no ads" | Questionnaire answered for a business finance app; not designed for children | Y-04-T13 | ⏳ Y-04-T13 |
| G10 | Metadata policy — no other platforms, no misleading claims, short description ≤ 80 | Builder refuses iPhone / iPad / iOS / Face ID / Touch ID / Apple in Play text | `mobile/store/build_metadata.py` (`NOT_ON_PLAY`) and tests | ✅ |
| G11 | Device and Network Abuse — self-updates | OTA limited to JavaScript run by Hermes and assets | [ADR-0025](../adr/0025-mobile-ota-update-policy.md) | ✅ policy |
| G12 | Pre-launch report clean; Android App Bundle | No crash / ANR on the device matrix; production profile builds an `.aab` | Y-04-T19 · `mobile/eas.json` (`production.android.buildType = app-bundle`) | ⏳ Y-04-T19 · ✅ AAB |
| G13 | Staged production rollout authorised | 20 % → 100 % after the project lead's approval | `.github/workflows/mobile-release.yml` (`promote` job) · [release runbook](release-runbook.md) | ✅ pipeline |

## Both stores — listing and release hygiene

| # | Check | Evidence | Status |
|---|---|---|---|
| B1 | Listing copy EN/FR approved in writing by the client; French signed off by the glossary reviewer | [Store listing copy — approvals](store-listing.md#approvals) | ⏳ client |
| B2 | Listing generated and within limits | `make mobile-metadata DRY_RUN=local` | ✅ |
| B3 | App icon, adaptive icon (incl. monochrome), splash and notification icon generated and valid (1024 px, no alpha on iOS, safe zone on Android, white-on-transparent notification icon) | `python3 mobile/scripts/gen_brand_assets.py --check` · `src/__tests__/app-config.test.ts` | ✅ · ⏳ visual check on Pixel / Samsung launchers |
| B4 | Version and build number bumped; changelog generated from Y-task commits | [Versioning policy](versioning.md) · `mobile/scripts/changelog.mjs` | ✅ |
| B5 | Sentry release `ca.numo9.app@<version>+<build>` with source maps | `mobile-release.yml` (`sentry` job; `ota` job uploads update source maps) | ✅ pipeline · ⏳ first symbolicated crash (Y-04-T17) |
| B6 | Rejection playbook ready | [Rejection playbook](rejection-playbook.md) | ✅ |

## Findings to fix before the first submission

1. ~~**Subscription screen link (A8, G7)**~~ — fixed by Y-02-T36 (2026-12-16): the subscription screen shows the plain
   text "Your subscription is managed by your organisation's owner on the Numo9 website." with no link or button, on
   both platforms; `subscription.test.tsx` asserts it.
2. **Purpose strings (A12)** — the generated Info.plist uses the libraries' generic strings and
   declares the microphone. Owner: Y-04-T07 (camera / photo / Face ID strings in EN and FR,
   `microphonePermission: false` on `expo-camera`).
3. **Privacy manifest (A15)** — `PrivacyInfo.xcprivacy` is not configured yet. Owner: Y-04-T07.
4. ~~**Web links in the shared refusal UI (A8, G7)**~~ — fixed by Y-02-T45 (2026-12-16): `GatedCard`,
   `GatedScreen` and `QueryErrorView` render no web packages / subscription link on either platform (the `webUrl`,
   `packagesUrl`, `onOpenWeb` and `canManage` props are kept for existing callers and ignored); they name the product
   and say to ask the organisation's owner. Tests: `feedback.test.tsx`, `errors.test.tsx`, `payroll-gating.test.tsx`.

2. ~~**Purpose strings (A12)**~~ — fixed by Y-04-T07 (2026-12-16): camera / photo / Face ID purpose strings in EN
   and FR (`InfoPlist.strings`), no microphone string (`microphonePermission: false`).
3. ~~**Privacy manifest (A15)**~~ — fixed by Y-04-T07 (2026-12-16): `ios.privacyManifests` in `app.config.ts`,
   checked by `scripts/privacy-scan.mjs` and `src/__tests__/privacy.test.ts`; answers in
   [privacy declarations](privacy-declarations.md). Still to do: project lead review, console entry.
4. **Web links in the shared refusal UI (A8, G7)** — found by Y-02-T36: `GatedCard` ("See packages on the web",
   `mobileUi.gated.seePackages`) and `GatedScreen`'s read-only state ("See the subscription on the web",
   `mobilePlatform.errors.readOnly.action`, used by `QueryErrorView` for every 402) open the web packages /
   subscription page — a link to buy elsewhere under Apple 3.1.1 / 3.1.3 and Play's payments policy. `GatedCard` now
   renders no link when `webUrl` is omitted (the Y-02-T35…T41 screens omit it); `GatedScreen` / `QueryErrorView` and
   the other callers still pass a URL. Owner: Y-01 refusal UI (`src/errors/screens.tsx`) and each Y-02 / Y-03 caller —
   drop the URL in store builds before the first submission.
