# Mobile versioning policy

Y-04-T17 · Deliverable Y-04. How the Numo9 app is numbered, how a release gets its changelog,
and how every build and over-the-air update is named in Sentry.

## Three numbers, three owners

| Number | Example | Where it lives | Who changes it |
|---|---|---|---|
| **App version** (semantic) | `1.2.0` | `mobile/package.json` `version` → `app.config.ts` `version` → iOS `CFBundleShortVersionString`, Android `versionName` | A developer, in the release pull request |
| **Build number** | `42` | EAS servers (`eas.json`: `cli.appVersionSource = "remote"`, `production.autoIncrement`) → iOS `CFBundleVersion`, Android `versionCode` | EAS, automatically on every production build — never committed |
| **Runtime version** | `1.2.0` | `app.config.ts` `runtimeVersion: { policy: "appVersion" }` | Follows the app version ([ADR-0025](../adr/0025-mobile-ota-update-policy.md)) |

The release tag is `mobile-v<app version>` (`mobile-v1.2.0`); the
release workflow (`.github/workflows/mobile-release.yml`) refuses a tag that does not match
`mobile/package.json`.

## Which part of the version to bump

| Change | Bump | Example |
|---|---|---|
| Incompatible change for users or for the API contract (minimum OS raised, a removed feature, a new required permission) | **major** | `1.4.2` → `2.0.0` |
| New screens or features, any native change (new Expo module, config plugin, permission string, SDK upgrade) | **minor** | `1.4.2` → `1.5.0` |
| Fixes only, shipped as a store build | **patch** | `1.4.2` → `1.4.3` |
| JavaScript / asset fix shipped over the air | **none** — an EAS Update on the release's runtime | stays `1.4.2` |

Any native change needs a new version (at least a minor), because the runtime version follows
the app version: a new binary must never accept updates made for an older one.

Pre-release builds (development, preview) use the same version as the next release and are told
apart by their bundle id (`ca.numo9.app.dev`, `ca.numo9.app.preview`) and EAS channel, never by a
`-beta` suffix (the stores reject non-numeric versions).

## Release procedure

```bash
# 1. In the release pull request: set "version": "1.2.0" in mobile/package.json, then
pnpm --filter @numo9/mobile run changelog                                 # preview the notes
# 2. After merge to main, on the merge commit
git tag mobile-v1.2.0 && git push origin mobile-v1.2.0                    # starts mobile-release.yml
```

## Changelog

`mobile/scripts/changelog.mjs` lists the commits between the previous `mobile-v*` tag and the new
one whose subject starts with Phase 7 task ids (`Y-0n-Tnn: …`, the commit rule of every Y task),
grouped by deliverable. Tags are compared as semantic versions (`1.10.0` after `1.9.0`).

```bash
node mobile/scripts/changelog.mjs --to mobile-v1.2.0            # Markdown, used in the job summary
node mobile/scripts/changelog.mjs --to mobile-v1.2.0 --format ids   # task ids for the release log
```

The workflow attaches the Markdown changelog to the run (`mobile-changelog` artifact). Store
"What's new" text is written for users from it and goes through `mobile/store/listing/*.json`
(`releaseNotes`, `changelog`) — the developer changelog is never pasted into a store.

## Sentry releases and source maps

- **Release name:** `ca.numo9.app@<version>+<build>` — e.g. `ca.numo9.app@1.2.0+42`. This is the
  `@sentry/react-native` default (`<bundle id>@<version>+<build>`); `mobile/src/config/release.ts`
  (`releaseName`, `currentReleaseName`) states it for code and tests, and the telemetry setup
  (Y-01-T30) must not override it. iOS and Android builds of one version have different build
  numbers, so each platform is its own Sentry release; dashboards group them by version.
- **Distribution / OTA updates:** an EAS Update keeps the binary's release and is identified by
  its update id (tag `expo-updates-update-id`, set by the SDK), so a crash is attributed to the
  update that ran.
- **Source maps of store builds** are uploaded during EAS Build by the Sentry Expo plugin's Xcode
  and Gradle steps (`SENTRY_AUTH_TOKEN` in the EAS "production" environment; plugin configured by
  Y-01-T30). The workflow's `sentry` job fails the release when either platform's Sentry release
  is missing (the upload did not run).
- **Source maps of OTA updates** are uploaded by the workflow's `ota` job right after
  `eas update` (`sentry-expo-upload-sourcemaps dist`).
- Acceptance proof (Y-04-T17): a deliberate test crash from a TestFlight / internal-track build
  shows in Sentry under `ca.numo9.app@<version>+<build>` with a symbolicated stack trace —
  recorded in the release log of the first beta.
