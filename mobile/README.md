# mobile — Numo9 for iOS and Android

Expo SDK 58 (managed workflow, Expo Router, Hermes, TypeScript strict). One role-aware app per
store (ADR-0023): owners and limited org roles get the owner experience, employees the employee
experience, a person who is both gets a role switcher.

```bash
pnpm install                                  # from the repository root
pnpm --filter @numo9/mobile start             # Metro; press i / a for a simulator
APP_VARIANT=development pnpm --filter @numo9/mobile ios   # dev client (ca.numo9.app.dev)
pnpm --filter @numo9/mobile typecheck
pnpm --filter @numo9/mobile test              # Node contract test + Jest (jest-expo, RNTL)
```

Bundle ids follow `APP_VARIANT`: `ca.numo9.app.dev` (development), `ca.numo9.app.preview`
(preview), `ca.numo9.app` (production) — see `app.config.ts`. Release tags are `mobile-vX.Y.Z`.

## Localisation contract (X-01-T25)

- `locales/en-CA.json`, `locales/fr-CA.json` — exported from `frontend/messages` (same keys, ICU
  MessageFormat) for the namespaces in `i18n.config.json`: `python3 ../scripts/i18n/export_mobile.py`
  (`--check` in CI). Never edit them by hand; translate in the web catalogues / the TMS.
- `src/i18n/contract.ts` — language = profile `locale` (`GET /api/v1/me`) → device languages
  (expo-localization `getLocales()`) → en-CA; i18next resources; formats with `@numo9/i18n-format`;
  missing message → English, reported like the web app. `pnpm --filter @numo9/mobile test` runs its
  tests (Node test runner).
- The fr-CA missing-key report and release gate cover these catalogues (surface `mobile`).

## Design system and formatting (Y-01-T04…T11)

- `src/theme/tokens.ts` is GENERATED from `packages/ui/tokens/tokens.json` (A-10) plus the mobile
  dark overrides `src/theme/tokens.dark.json` by `pnpm tokens` (Style Dictionary 5); CI runs
  `pnpm tokens:check`. `ThemeProvider` follows the phone's light/dark and text size (cap 200 %).
- `src/ui` — every screen builds from these components (barrel `@/ui`); no user-visible text of
  their own except the `mobileUi` catalogue namespace.
- `src/i18n` — `I18nProvider`, `useT`, `useI18n().setLanguage`; `pnpm check-i18n` fails on missing
  keys / bad ICU and warns when fr-CA is > 30 % longer than en-CA.
- `src/format` — money (`$1,017.00` / `1 017,00 $`, same as the web), org-time-zone dates, relative
  dates, percent, spoken money for screen readers; `useFormat(org.timeZone)` binds them.
- Tests: `renderWithProviders(ui, { locale, colorScheme, fontScale, wrappers })` from
  `src/test/render.tsx`.

## Tooling (Y-01-T03)

| Command (from the repository root)      | What it runs                                                |
| --------------------------------------- | ----------------------------------------------------------- |
| `pnpm --filter @numo9/mobile lint`      | ESLint 9 flat config `eslint.config.js` (Expo + a11y)       |
| `pnpm --filter @numo9/mobile typecheck` | `tsc --noEmit` (strict)                                     |
| `pnpm --filter @numo9/mobile test`      | Node contract test + Jest (jest-expo, RNTL, MSW)            |
| `pnpm --filter @numo9/mobile knip`      | Knip (`knip.json`: Expo Router `app/` routes are entries)   |
| `pnpm run format:check`                 | Prettier with the root `.prettierrc.json` (shared with web) |

- **ESLint**: `eslint-config-expo/flat` plus every rule of `eslint-plugin-react-native-a11y`.
  That plugin (3.5) declares `eslint <= 8` as its peer and ships only eslintrc configs; its rules
  use no API removed in ESLint 9, so `eslint.config.js` registers the plugin object and its
  `configs.all.rules` in a flat block (the pnpm peer warning is expected). `has-accessibility-hint`
  is off: a hint is optional, role + label are required.
- **Jest**: every file in `src/test/setup/` runs before each test file (sorted by name) — add your
  own file (`20-mmkv.ts`, …) instead of editing another one.
- **Git hooks — pre-commit, not Husky.** The repository already uses the Python
  [pre-commit](https://pre-commit.com) framework (`.pre-commit-config.yaml`). Husky would replace
  `.git/hooks/pre-commit` and fight it, so the mobile tools are local pre-commit hooks instead:
  - `mobile-lint-staged` — `lint-staged --no-stash` with `lint-staged.config.js` (ESLint on the
    staged files, `tsc --noEmit` for the project; Prettier is the shared `prettier` hook).
    pre-commit already stashes unstaged changes, hence `--no-stash`.
  - `commitlint` (`commit-msg` stage) — `commitlint.config.js`: conventional rules adapted to
    our subjects `<TASK-ID>: <subject>` (`Y-01-T03: …`, `Y-01-T05, Y-01-T06: …`,
    `X-03-T11…T12: …`), conventional `feat(scope): …` still valid, header ≤ 100 characters.

  Install once per clone: `pre-commit install` (installs the `pre-commit` and `commit-msg` hook
  types, `default_install_hook_types`).

- **CI**: the `mobile` job in `.github/workflows/ci.yml` runs lint, typecheck, Jest, the token and
  API drift checks and the i18n check.

## API client (Y-01-T12)

The app calls the **internal API** `/api/v1/*` (the web app's API), typed from its OpenAPI
document:

- `docs/api/openapi-internal-v1.json` — `manage.py spectacular` (numo9.settings.test, no
  database), committed; `src/api/schema.d.ts` — openapi-typescript, committed. Never edit them.
- After a backend API change: `cd backend && source ../.agent-env && cd ../mobile && pnpm api:gen`
  (or with any venv that has `backend/requirements/dev.txt`; `$NUMO9_PYTHON` picks the
  interpreter). `pnpm api:gen -- --types-only` rebuilds the types from the committed JSON.
  CI runs `pnpm api:check`, which regenerates both into a temp dir and fails on drift.
- `createApiClient({ tokens, activeOrg })` from `@/api` returns an openapi-fetch client:
  `api.GET("/api/v1/me")`, `api.POST("/api/v1/o/{org}/invoices", { params: { path: { org } }, body })`.
  Each request carries `Authorization: Bearer` (TokenProvider), `X-Numo9-Org`, `X-Request-ID`
  (`mob-…`, the support reference the backend echoes), `X-Client`
  (`numo9-mobile/1.0.0 (ios 18.2)`) and, on POST/PUT/PATCH/DELETE, an `Idempotency-Key` (a key
  the caller sets — the write queue's per-job key — is kept).
- **Active organisation.** The backend has no `X-Organisation-Id`; it reads the organisation
  from the URL (`/api/v1/o/{org}/…`, every organisation-scoped endpoint) or from the
  **`X-Numo9-Org`** header (endpoints whose URL names none), and answers 400 when both are given
  and differ (`numo9.tenancy.middleware`). So: pass `org` in the path of `/o/{org}/` endpoints;
  the client adds `X-Numo9-Org` from the `activeOrg` getter only when it agrees with the URL.
- Base URL: `EXPO_PUBLIC_API_BASE_URL` → `extra.apiBaseUrl` (app.config.ts) → variant default
  (`http://localhost:8000`, `https://staging.numo9.ca`, `https://app.numo9.ca`).
- Tests: `src/test/msw.ts` (`server`, `http`, `HttpResponse`, `apiUrl`) and `src/test/api.ts`
  (`createTestApiClient`, `fakeTokens`). MSW runs for every Jest file with unhandled requests as
  errors; Node's fetch replaces the expo/fetch stub (`src/test/environment.js`).

## Endpoint manifest and tenant sweep (Y-01-T36)

`src/api/endpoints.manifest.json` lists **every** endpoint the app calls (method, path, scope,
and the resource kind of each id parameter). It is the single source of the mobile tenant sweep:
`backend/tests/test_mobile_tenant_sweep.py` (CI, marker `tenant_isolation`) and
`scripts/tenant-sweep.ts` (staging). `src/api/__tests__/endpoints-manifest.test.ts` scans `src/`
and `app/` for API path literals and **fails when one is missing from the manifest** — when a
feature calls a new endpoint, add it to the manifest in the same change (and, if it has a new id
kind, an Org 2 row for that kind in `backend/tests/mobile_sweep_helpers.py`). Details:
`docs/mobile/tenant-sweep.md`.

## Entitlements on screens (Y-01-T37)

`useEntitlement("payroll.hr_leave.write")` from `@/entitlements` says whether the active
organisation may use a feature (`state`: `allowed` / `gated` / `loading`, plus `productName` and
`packages` for the GatedCard). It reads `GET /api/v1/o/{org}/entitlements` (mount
`<EntitlementsProvider api={api}>` once) and the 402s of the session: call
`useReportGated()(error)` in a mutation's `onError` and the product's write buttons disappear at
once (a downgrade mid-session), then the bootstrap is refetched. Hide or disable write buttons
when `state === "gated"`; show `GatedScreen` (`@/errors`) for the refused call.

## API errors (Y-01-T13)

`unwrap(api.GET(…))` returns the data or throws one of these (`@/api`, `src/api/errors.ts`), all
`ApiError` with `status`, `code` (the backend's stable code), `message` (already in the user's
language) and `reference` (the `X-Request-ID`, shown as the support reference):

| Response                | Error                                                                                                             |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------- |
| 400                     | `ValidationError` — `fieldErrors` (`"lines.1.amount"` paths), `formErrors`                                        |
| 401                     | one `refresh()` + retry in the transport; then `onAuthFailure()` and `UnauthenticatedError`                       |
| 402                     | `GatedError` — `kind` `feature` (`product`, `productName`, `packages`) or `read_only` (`readOnlyReason`, `since`) |
| 403                     | `PermissionError` — `reason` (code), `explain`                                                                    |
| 404                     | `NotFoundError`                                                                                                   |
| 409                     | `ConflictError` — `latest` (body without detail/code, e.g. `version`), `etag`                                     |
| 429                     | retried after `Retry-After` (or 1 s, 2 s) up to 2 times, ≤ 30 s each; then `RateLimitedError` (`retryAfterMs`)    |
| 5xx, network (status 0) | `RetryableError` — not retried by the client (the caller or write queue decides)                                  |

## Data layer: organisation state, query cache, send queue, connectivity (Y-01-T22…T25)

ADR-0024: the app needs a connection. The query cache only speeds up start; the send queue only
protects work already submitted; ledger actions are online-only.

- **`@/state`** — `useOrgStore` (zustand, persisted in plain MMKV `numo9.state`):
  `{ activeOrgId, role, setActiveOrg(orgId, role), clear() }`; `getActiveOrgId` is the API
  client's `ActiveOrgGetter` (`createApiClient({ tokens, activeOrg: getActiveOrgId })`);
  `useActiveOrgId()`. The role comes from `/api/v1/me/organisations` (`OrgRole`).
- **`@/storage`** — `openEncryptedStorage(id)`: MMKV AES-256 with a random key created once and
  kept in the secure store (`numo9.storage-key.v1`, `AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY` so the
  background flush can open it). The key store is the `SecureKeyProvider` interface; the default
  is `expoSecureKeyProvider` (expo-secure-store), `setSecureKeyProvider()` replaces it.
- **`@/query`** — `QueryProvider` (app root) restores the encrypted persisted cache
  (`numo9.query-cache`, max age 24 h, discarded on a new app version) before queries run, then
  saves it; `meta: { persist: false }` keeps a query off disk.
  - Keys: **always** `orgKey(orgId, …)` → `["u", user, "o", org, …]` or `userKey(…)` →
    `["u", user, …]`; `useOrgKey(…)` for the active organisation. The auth layer registers the
    user with `setCurrentUserGetter(() => userId)` (unset → `"anon"`). No cross-org reuse.
  - Stale times: `STALE_TIMES` / `staleTimeFor(kind)` — `live` 30 s, `list` 60 s, `detail` 30 s,
    `reference` 15 min, `profile` 5 min, `document` 1 h; `orgQueryOptions({ orgId, kind, key,
queryFn })`. Queries retry network / 5xx twice, never 4xx; mutations never retry.
  - `useLastUpdated(queryKey)` → `{ updatedAt, label }`, label "Updated 10:42" /
    "Mis à jour à 10 h 42" (phone's time zone).
  - `purgeAll()` (sign out: cache in memory and on disk, send queue, active organisation),
    `purgeOrg(orgId)` (organisation access removed: its cache and jobs).
- **`@/queue`** — the persistent send queue (encrypted MMKV `numo9.send-queue`):
  - Feature modules register a sender at import:
    `registerJobHandler("expense-draft", ({ payload, orgId, headers }) => unwrap(api.POST(…, {
params: { path: { org: orgId } }, body: payload, headers })))` — `headers` carries the job's
    `Idempotency-Key`, created once at `enqueue()` and reused on every retry.
  - `enqueue({ type, orgId, payload, description })`; types `capture-upload`, `expense-draft`,
    `leave-draft`, `timesheet-entry`, `invoice-draft` (typed payloads by augmenting
    `JobPayloads` in `@/queue/types`).
  - Status `pending` → `sending` → `done`, or `failed` with `lastError` (server message, code,
    reference). Network / 5xx / 429 / 401 retry with exponential backoff + jitter (2 s … 5 min,
    8 attempts, then failed); other 4xx fail at once; `JobFailure(message, { retryable })` from a
    handler decides itself. A job cut by an app kill restarts with the same key.
  - Flush: on enqueue, on start / foreground and NetInfo reconnect (`QueueRuntime` in
    `app/_layout.tsx`), on the next retry timer, and from the background task
    `numo9.send-queue.flush` (expo-background-task, best effort ≥ 15 min).
  - `useQueue()` → `{ items, counts }`, `useQueueCounts()`, `retryJob`, `removeJob`,
    `flushQueue`, `clearQueue`, `removeOrgJobs`. Screen: `app/queue.tsx` (`QueueScreen`).
- **`@/net`** — `useOnline()`, `isOnline()`, `onReconnect()`, `checkConnection()`;
  `useOnlineAction()` → `{ online, disabledReason, guard }`: pass `disabledReason` to the
  ledger action's `Button` / `ConfirmSheet` ("Needs connection") and wrap the handler in
  `guard()`; nothing is queued. `<ConnectivityGate>` around each tab's content shows
  `OfflineScreen` (items waiting + Retry) while offline.
- Tests: `src/test/setup/20-mmkv.ts` (in-memory MMKV shared per id — `resetMockMMKV()`,
  `mmkvEntries(id)` in `src/test/mmkv.ts`), `21-data-layer.ts` (NetInfo, secure store, task
  manager, background task); `setNetworkOnline()` / `goOnline()` (`src/test/net.ts`);
  `renderWithProviders(ui, { queryClient })` wraps a `QueryClientProvider` (fresh
  `createTestQueryClient()` by default).

## Telemetry (Y-01-T30) — `@/telemetry`

Sentry React Native (errors, performance, release health). `initTelemetry()` once at module scope
of the root layout; without a DSN (`EXPO_PUBLIC_SENTRY_DSN` → `extra.sentryDsn`) it is off and
every call is a no-op. `release` = `currentReleaseName()` (`ca.numo9.app@<version>+<build>`, the
SDK default — never override), `environment` = APP_VARIANT, traces 20 % in production, 100 % in
preview, 0 in development. No screenshots, view hierarchy, replay or default PII.

- **Scrubbing** (`src/telemetry/scrub.ts`, `beforeSend` / `beforeSendTransaction` /
  `beforeBreadcrumb`): amounts (`$1,017.00`, `1 017,00 $`, `"1250.00"`), emails, phones, SIN
  (9 digits, grouped or not), bank / card numbers, postal codes, tokens, every URL query string
  and fragment, values under sensitive keys (`email`, `firstName`, `amount`, `bankAccount`…),
  device and server names. UUIDs and `mob-…` request ids are kept for support. A typed `ApiError`
  is sent as `"<Name> <status> <code>"` + tags `api.status`, `api.code`, `request_id` — never its
  message (user text).
- **User**: `setTelemetryUser({ id, name, email })` after sign-in sends only SHA-256(`numo9:<id>`)
  (expo-crypto) and registers the name/email as known values removed from all text (names match no
  pattern); `clearTelemetryUser()` on sign-out.
- `reportError(error, context)` → Sentry event id (or null); `wrapRoot` = `Sentry.wrap`.
- **Source maps**: `metro.config.js` uses `getSentryExpoConfig` (Debug IDs); the
  `@sentry/react-native/expo` plugin in `app.config.ts` uploads during EAS Build when
  `SENTRY_AUTH_TOKEN` (+ `SENTRY_ORG`, `SENTRY_PROJECT`, optional `SENTRY_URL`) is set, and is
  turned off without a token. OTA updates: `sentry-expo-upload-sourcemaps dist`
  (docs/mobile/release-runbook.md).

## Remote config, forced update, kill-switches (Y-01-T31) — `@/config`

- `GET /api/v1/mobile/config` (no auth; `X-Client`, `Accept-Language`) →
  `{ min_supported_version: { ios, android }, flags: { "<flag>": bool }, urls: { support, privacy,
status } }`. **`parseRemoteConfig` in `src/config/remoteConfig.ts` is the only reader** — tolerant
  (envelope, camelCase, one version string, flag shapes, junk dropped, never throws); align it there.
- `RemoteConfigProvider` fetches on mount and when the app returns to the foreground (≥ 5 min
  apart), caches the last good config in a plain MMKV store (`deviceStore("numo9.remote-config")`)
  so the minimum and kill-switches apply at the next start before the network answers. A failed
  fetch keeps the cached / default config — it never blocks the app.
- `useRemoteConfig()` → `{ config, status, fetchedAt, appVersion, platform, updateRequired,
refresh }`; `compareVersions` (semver, missing parts = 0, pre-release < release).
- `ForcedUpdateGate` renders `ForcedUpdateScreen` when the app version < the platform minimum: store
  link (Android `market://` → Play web page; iOS `urls.app_store` → `EXPO_PUBLIC_APP_STORE_ID` →
  App Store search), "Check again", support link.
- Kill-switch: a flag that is **absent is on**, `false` is off. `useFeature(flag)`,
  `withFeature(flag, { feature, Fallback })(Screen)`, `<FeatureUnavailable feature />`
  ("Temporarily unavailable" + status link). Outside a provider everything is on.
- Jest: `src/test/setup/30-platform.ts` replaces `@/config/storage` with in-memory stores.

## Privacy (Y-01-T29) — `@/privacy`

- `PrivacyModeProvider` / `usePrivacyMode()` (`privacyMode`, `setPrivacyMode`,
  `togglePrivacyMode`), persisted in `deviceStore("numo9.privacy")`; `PrivacyModeSwitch` for
  Settings. `AmountText` follows it when `masked` is unset — screens need nothing extra: dots, read
  "Amount hidden"; long press (or the screen-reader action "Show amount") reveals that one amount
  for `REVEAL_MS` (10 s). `masked` = always hidden, `masked={false}` = never (e.g. keypad entry).
- `PrivacyShield` covers the app while `AppState` is `inactive` / `background` (iOS: blur + brand
  mark and the native `enableAppSwitcherProtectionAsync`; Android: opaque brand cover).
- `useScreenCaptureBlock(enabled?)` on SIN / bank / pay stub / T4 screens (expo-screen-capture,
  per-screen key; Android FLAG_SECURE also blanks the recents preview).

## Store privacy declarations (Y-04-T07)

- `docs/mobile/privacy-declarations.md` — the data inventory and the App Privacy / Data safety
  answers. A change that sends a new kind of data, adds a native module or a permission updates it
  (and `PRIVACY_MANIFEST` in `app.config.ts`) in the same pull request; never through OTA.
- iOS permission texts: `locales/ios/{en,fr}.json` (`{ "ios": { "<Info.plist key>": "…" } }`,
  hand-written — not exported from the web catalogues); English is also the plugins' text.
- `pnpm privacy:check` (`scripts/privacy-scan.mjs`) — required-reason APIs of every linked native
  module vs the app's privacy manifest; run after an SDK upgrade. `src/__tests__/privacy.test.ts`
  runs it.

## Over-the-air updates (Y-04-T18, ADR-0025) — `@/updates`

- `UpdateRuntime` (mounted by `AppProviders` inside the snackbar provider; `updateRuntime={false}`
  turns it off): on every return to the foreground, `createUpdateChecker` (over expo-updates) checks
  (≤ 1 per 30 min, never two at once, errors swallowed), downloads, and shows "A new version of
  Numo9 is ready. · Restart" once per update (`mobileUpdates` strings). Cold start stays
  expo-updates' own `ON_LOAD` check; nothing runs when updates are off (dev, no `EAS_PROJECT_ID`).
- `pnpm ota publish|rollout|rollback …` (`scripts/ota.mjs`) — dry run unless `--execute`;
  commands and guards in docs/mobile/release-runbook.md#ota-updates.

## Errors and refusal screens (Y-01-T32) — `@/errors`

- `QueryErrorView({ error, onRetry, compact, org, canManage, onOpenWeb, onBack })` /
  `renderApiError(error, options)` — the one mapping of `@/api` errors: `GatedError` →
  `GatedScreen` (GatedCard with `productName` from the 402 body, "Included in Payroll"; read-only
  organisation → reason + web link; never redirects), `PermissionError` → `PermissionScreen` (the
  backend's reason + Ref), `NotFoundError` → `NotFoundScreen` ("Not found in this organisation",
  never data), session / conflict / rate-limit / network / 5xx / validation / unknown →
  `ErrorState` with cause, fix, "Try again" and Ref. Non-API errors and 5xx go to telemetry.
- `AppErrorBoundary({ onReset })` — global boundary: `CrashScreen` (Try again re-mounts, Ref from the
  Sentry event id); API errors thrown in render show their state and aren't reported as crashes.
  `RouteErrorBoundary` fits Expo Router's per-route `export { RouteErrorBoundary as ErrorBoundary }`.
- `packagesWebUrl(org)` → `<base>/o/<org>/settings/subscription`. `app/+not-found.tsx` →
  `RouteNotFoundScreen` ("Go to Home").

## Mounting the platform layers (for the app shell)

`app/_layout.tsx` is composed by the shell; the platform pieces go in this order:

```tsx
initTelemetry(); // module scope, before any render
export default wrapRoot(function RootLayout() {
  return (
    <I18nProvider profileLocale={me?.locale}>
      <ThemeProvider>
        <AppErrorBoundary onReset={() => queryClient.resetQueries()}>
          <RemoteConfigProvider>
            <ForcedUpdateGate>
              <PrivacyModeProvider>
                <PrivacyShield>{/* auth, query client, queue, Stack… */}</PrivacyShield>
              </PrivacyModeProvider>
            </ForcedUpdateGate>
          </RemoteConfigProvider>
        </AppErrorBoundary>
      </ThemeProvider>
    </I18nProvider>
  );
});
```

I18n and theme sit outside the boundary so the crash screen is translated and themed; the
forced-update gate comes before sign-in (the config needs no auth); `PrivacyShield` is the last
visual layer so it covers everything. After sign-in call `setTelemetryUser({ id, name, email })`,
on sign-out `clearTelemetryUser()`.

## Sign-in, session and app lock (Y-01-T16…T19)

`@/auth` (session, tokens, keychain) and `@/features/auth` (screens); routes in `app/(auth)/`
(`/sign-in`, `/verify-email`, `/two-factor`, `/unlock`, `/enable-biometrics`). The root layout
must mount `<SessionProvider>` (inside `I18nProvider`) above them; the shell routes on
`useSession((s) => s.status)`.

- **Backend contract** (`numo9.mobile`): native sign-in = `POST /oauth/token/` form-encoded,
  `grant_type=password`, `client_id=numo9-mobile`, `scope=mobile`, `username`, `password`,
  optional `otp` (TOTP or recovery code). Errors are OAuth errors with Numo9's `code`
  (`auth.invalid_credentials`, `auth.email_unverified`, `auth.mfa_required`, `auth.mfa_invalid`,
  `auth.account_locked` → 429 + `Retry-After`, `auth.captcha_required`) → `AuthError.kind`.
  `Accept-Language` follows the app's language. Refresh = `grant_type=refresh_token` (rotates;
  reusing an old refresh token revokes the whole sign-in). After a sign-in the app registers the
  installation (`POST /api/v1/mobile/devices`, binding the device to the sign-in's token family);
  sign-out = `DELETE /api/v1/mobile/devices/{id}` (revokes every token of that sign-in), or —
  when no device was registered — RFC 7009 `POST /oauth/revoke/` of the refresh token. These
  endpoints are not in `schema.d.ts` yet: `src/auth/http.ts` is a small typed fetch wrapper.
- **No "Sign in with the web" (PKCE)**: the backend allows only the `password` and
  `refresh_token` grants for `numo9-mobile` (`numo9.mobile.oauth.GRANTS`; the client has no
  redirect URI), so the authorization-code flow is not available for this client. The native
  screen is the only sign-in; expo-auth-session is not used. Adding PKCE needs the backend to
  allow `authorization-code` + a `numo9://` redirect URI for the client first.
- **Verify your email / resend**: the backend sends a new verification link every time an
  unverified person signs in, so "Send the link again" and "I've opened the link" repeat the
  sign-in with the credentials kept in memory (never stored).
- **Keychain only** (`src/auth/storage.ts`, expo-secure-store,
  `AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY`): refresh token, installation id, registered device id,
  email, app-lock settings. The access token stays in memory. Sign-out deletes all of it but the
  installation id, then runs the hooks of `registerSignOutHook(fn)` (query cache, org store, send
  queue purge) — every hook runs even if one throws.
- **TokenProvider** (`tokenProvider`, or `session.tokens`): refreshes an expired access token
  before the request (one refresh shared by every caller); the transport's own single-flight
  401 refresh is reused. A second refresh within 5 s returns the new token (never two rotations
  in a row). Offline / 5xx during a refresh keeps the session; a refused refresh token signs out
  (`endedReason: "session_ended"`, explained on the sign-in screen).
- **Session states** (zustand): `restoring` (start-up), `signedOut`, `needsTwoFactor`, `locked`,
  `signedIn`.
- **2FA**: one code field with one-time-code autofill (`textContentType="oneTimeCode"`, Android
  `autoComplete="sms-otp"`), 6 digits submit by themselves; recovery-code mode. "Attempts left"
  is shown when the token endpoint sends `remaining_attempts` — the backend does not send it
  today (the lockout after 5 failures is shown with its wait).
- **Biometric unlock** (`src/auth/biometrics.ts`): offered once after a full sign-in ("Use Face
  ID next time?"; "Not now" is remembered). Enrolment writes a random marker into a keychain item
  with `requireAuthentication` — iOS `biometryCurrentSet`, Android Keystore key invalidated by a
  new enrolment — so a changed biometric set makes the item unreadable → biometric unlock is
  switched off and the **Numo9 password** is required (then offered again). Also compared without
  a prompt: enrolled level and sensor types recorded at enrolment. Not detectable on devices
  whose Keystore keys survive a new enrolment: adding a finger of the same kind (documented gap).
  Fallbacks: password (a full sign-in at the token endpoint, 2FA included), the phone's passcode
  only after the OS locked the sensor out. App lock = biometric unlock on: cold start → locked;
  background ≥ 1 / 5 / 15 min (default 5, `AppLockSettings`) → locked. Without biometric unlock
  the app does not lock itself (the phone's own lock applies).
- Strings: namespace `mobileAuth` plus the web's `auth.*` texts. Tests: `src/test/auth.ts`
  (`createTestSession`, `fakeBiometrics`, `tokenEndpoint`, `devicesEndpoint`),
  `src/test/authFlow.tsx`, native mocks in `src/test/setup/25-auth.ts`.

## Shell and navigation (Y-01-T20, T21, T27, T28, T34)

`app/_layout.tsx` = `initTelemetry()` + `installSessionLayers()` at module scope, then
`<AppProviders><RootNavigator /></AppProviders>` (`src/shell/`). `AppProviders` mounts the platform
layers in the order above, then `SessionProvider` → `QueryProvider` (+ `QueueRuntime`) →
`ApiProvider` (+ `SessionBridge`) → `SnackbarProvider` → `ShellProvider`. Tests render the real
routes with `renderApp({ session, initialUrl })` from `src/test/shell.tsx` (MSW handlers:
`shellEndpoints({ organisations, employees, unread, me })`, `organisation()`,
`signedInSession()`).

- **Session wiring** (`src/shell/SessionBridge.tsx`): query keys carry the person
  (`setCurrentUserGetter(signedInUserKey)`; the id is `userKeyForEmail(email)` — an FNV-1a digest
  of the keychain email, readable before any request so the speed cache works at start; `/me` has no
  user id). Sign-out hook: `purgeAll()`, `clearTelemetryUser()`, shell preferences.
  `GET /api/v1/me` → `setTelemetryUser` and the profile language (`useShellPrefs.profileLocale`).
- **Routing** (`RootNavigator`, `SessionRouter`): `/` (`ShellGate`) sends to sign-in / 2FA /
  unlock / organisation chooser / "not set up yet" / the experience's Home. Everything signed-in is
  behind `Stack.Protected guard={signedIn || locked}`; the app lock pushes `/unlock` over the open
  screen; a sign-out clears the stack to `/sign-in`.
- **API client for screens**: `useApi()` (`@/shell`) — the app client (session tokens, active org
  header); tests inject one with `renderApp({ api })` / `<ApiProvider client>`.
- **Experiences** (`@/features/shell`): `useShell()` → `{ status, organisations, activeOrg,
experiences, experience, setExperience, tabs, homeRoute, switchOrg, openOrgSwitcher }`.
  Roles come from `/api/v1/me/organisations` (`membership.role`; `founding` added for the badge);
  `employee` role → employee tabs; other roles + `GET /api/v1/me/employee` 200 → both, with the
  header role switcher (choice kept per organisation). **`tabsForRole(experience, role)`** in
  `src/features/shell/roles.ts` is the one place limited roles hide tabs (Y-02-T46).
- **Organisation switcher**: header avatar → sheet (role, Demo / Trial / Founding / Read-only
  labels, search above 7, Sign out). Switching sets `@/state` (persisted) and goes to `/`; query keys
  carry the organisation id, so no data of the previous organisation is shown.

### Route map

| Route                                            | File                                                      | Screen (replace the export in `src/features/<area>/`)                          |
| ------------------------------------------------ | --------------------------------------------------------- | ------------------------------------------------------------------------------ |
| `/`                                              | `app/index.tsx`                                           | `ShellGate`                                                                    |
| `/home` `/sales` `/capture` `/approvals` `/more` | `app/(owner)/*.tsx` (tabs, `ExperienceTabs`)              | `OwnerHomeScreen` (home), `SalesTab`, `CaptureTab`, `ApprovalsTab`, `MoreTab`  |
| `/me` `/pay` `/requests` `/time`                 | `app/(employee)/*.tsx`                                    | `EmployeeHomeScreen`, `PayTab`, `RequestsTab`, `TimeTab`                       |
| `/search`, `/notifications`                      | `app/search.tsx`, `app/notifications.tsx`                 | `SearchScreen`, `NotificationsScreen`                                          |
| `/org/:orgId/:kind/:id`                          | `app/org/[orgId]/[kind]/[id].tsx`                         | `LinkScreen` (`@/links`)                                                       |
| `/bills/:id` `/expense-claims/:id`               | `app/bills/[id].tsx`, `app/expense-claims/[id].tsx`       | `BillDetailScreen`, `ExpenseClaimDetailScreen` (approvals)                     |
| `/tax-payments/:id`                              | `app/tax-payments/[id].tsx`                               | `TaxPaymentDetailScreen` (more)                                                |
| `/invoices/:id`                                  | `app/invoices/[id].tsx`                                   | `InvoiceDetailScreen` (sales)                                                  |
| `/invoices/new` `/invoices/:id/edit` `…/send`    | `app/invoices/new.tsx`, `app/invoices/[id]/*.tsx`         | `InvoiceCreateScreen`, `InvoiceEditScreen`, `InvoiceSendScreen` (placeholders) |
| `/invoices/:id/pdf` `…/revisions/:n`             | `app/invoices/[id]/pdf.tsx`, `…/revisions/[revision].tsx` | `InvoicePdfScreen`, `SupersededRevisionScreen` (sales)                         |
| `/captures/:id`                                  | `app/captures/[id].tsx`                                   | `CaptureReviewScreen` (capture)                                                |
| `/pay-stubs/:id` `/slips/:id`                    | `app/pay-stubs/[id].tsx`, `app/slips/[id].tsx`            | `PayStubDetailScreen`, `SlipDetailScreen` (pay)                                |
| `/leave/:id`                                     | `app/leave/[id].tsx`                                      | `LeaveRequestDetailScreen` (requests)                                          |
| `/queue`, `(auth)/*`                             | unchanged                                                 | `QueueScreen`, sign-in screens                                                 |

Feature agents: implement the screen in `src/features/<area>/` under the same exported name (the
placeholders live in `placeholders.tsx`); the route files stay one line. Tab content is already
inside `ConnectivityGate`; record screens read `useLocalSearchParams<{ id: string }>()`. A new
record route must be added to `RECORD_SCREENS` in `src/shell/RootNavigator.tsx` (protected + title)
and, if links point at it, to `src/links/parse.ts`.

### Deep links (`@/links`)

`parseRecordLink(url)` accepts `numo9://org/<org>/<kind>/<id>`, `https://app.numo9.ca/org/…`
(and `staging.numo9.ca`), and the web app's record pages (`/o/<org>/purchases/bills/<id>`,
`…/purchases/expense-claims/<id>`, `…/purchases/capture/<id>`, `…/tax/payments/<id>`,
`…/sales/invoices/<id>`). Kinds: `bills`, `expense-claims`, `tax-payments`, `invoices`,
`capture`, `pay-stubs`, `slips`, `leave` (`recordRoute(kind, id)`). System URLs go through
`app/+native-intent.tsx` (`redirectLink`): a record link is remembered and the app opens `/`, which
opens `/org/…` once the session and organisations are ready (also after sign-in / unlock).
`LinkScreen` asks "Switch to <Org>?" (ConfirmSheet) before switching; an organisation the person
can't open → "Not found in this organisation". `app.config.ts`: `associatedDomains`
`applinks:<host>` and Android `intentFilters` (`autoVerify`, `/org/`, `/o/`) for `app.numo9.ca`
(production) / `staging.numo9.ca` (preview). The web host serves
`/.well-known/apple-app-site-association` and `/.well-known/assetlinks.json`
(`frontend/src/mobile/appLinks.ts`; env `NUMO9_APPLE_TEAM_ID`, `NUMO9_IOS_BUNDLE_IDS`,
`NUMO9_ANDROID_PACKAGES`, `NUMO9_ANDROID_CERT_SHA256`).

### Push (`@/push`)

`requestPushPermissionAfter("approval" | "capture")` — call it after the person's first approval
or capture (never at launch; asked once per installation). With the permission, the Expo push
token is registered through `POST /api/v1/mobile/devices` (`push_token`, same installation id as the
sign-in registration) at every signed-in start (`PushRuntime`, only when it changed). Android
channel `default`. Foreground → in-app Snackbar banner with "Open"; tap (warm or cold start) →
`openNotification(data)` → the link router above (payload `{ link, tag, event, organisation }`).
Jest: `src/test/setup/40-push.ts` + `src/test/push.ts` (`notificationsMock()`, `receivePush`,
`tapPush`).

### Home, Needs-you and banking (Y-01-T34, Y-02-T05…T11, Y-03-T04)

- `OwnerHomeScreen` (`src/features/home`): one `GET /api/v1/mobile/home?sections=<all>` (key
  `ownerHomeKey(org)`); each card's gated / forbidden / error state is drawn by `SectionCard`, whose
  "Try again" asks `?sections=<card>` and merges it into the cache (`useRetrySection`). Money in /
  out chart: `MoneyInOutChart` (react-native-svg, month buttons read "October: in $12,400.00, out
  $9,100.00"). Needs-you: `useNeedsYou(org)` (`GET /api/v1/mobile/needs-you`), `/needs-you`
  (`NeedsYouScreen`), swipe right on a bill / claim → ConfirmSheet that only opens the record; swipe
  left → local one-day snooze (`useSnoozeStore`, plain MMKV `numo9.state`, per user + org).
- Banking (`src/features/banking`): `/banking` (`BankAccountsScreen`, export `BANKING_ROUTE` for the
  More tab), `/banking/<id>` (register, FlashList, `?direction=&reconciled=&order=newest&limit=&
offset=`), `/bank-transactions/<id>`, `/spend-money` and `/receive-money` (`SpendReceiveScreen
mode="spend" | "receive"`, `?account=<bank account id>`). Submit sends one `Idempotency-Key` per
  request body (the backend replays it); F-07 refusals: `negativeCashOf(error)`.
- `EmployeeHomeScreen` (`src/features/home`): `GET /api/v1/me/employee` (+ `…/leave` when the
  package has leave) → next pay date (`cards.next_pay`, from the employee's pay schedule; none →
  "Not scheduled yet"), latest pay stub, the running-timer slot, leave balances and pending
  requests; a person not linked to an employee record sees why.
- Test data: `src/test/fixtures/home.ts`, `src/test/fixtures/banking.ts`.

### Invoices (Y-02-T12…T15, T19…T21) — `src/features/sales/invoices/`

- Sales tab = `InvoicesListScreen`: filters All / Draft / Awaiting payment / Overdue / Paid / Revised
  (`tab` of `GET /o/{org}/invoices`; counts = the response's `tabs`, the web list's numbers — the
  backend added the `revised` tab), server search, 50 a page (FlashList + "Show more invoices").
- `InvoiceDetailScreen` (current revision; `?revision=n` from a link → fresh fetch + "Updated to
  101-2"), `RevisionHistorySheet` (diffs from `…/revisions/{n}/diff`), `SupersededRevisionScreen`,
  `InvoicePdfScreen` (saved under the document directory, `device.ts`), `PayLinkSheet` (chain pay
  link), `ReminderSheet` (`POST …/reminders/send`, `dry_run` = preview).
- Navigation targets for create / edit / send: `invoiceRoutes` and `useInvoiceSendAction` in
  `navigation.ts` (placeholders until Y-02-T16…T18). Strings: `mobileInvoices` + the web's `sales`.
- Tests mock `@/features/sales/invoices/device` (clipboard, share, file system); fixtures and MSW
  handlers in `src/test/invoices.ts`.

### Notifications, search, settings, organisation state, roles (Y-02-T42…T46, T51; Y-04-T08, T25)

- **Notifications centre** (`@/features/notifications`, `/notifications`): `GET /o/{org}/notifications`
  (pages via `before`), unread dots, tap → `POST …/{id}/read` + `openLink(link, router)` (an app record
  through the link router, else the web page in the in-app browser), "Mark all as read", "Show older".
  Preferences `/settings/notifications`: push on / off per type (`PATCH …/notifications/preferences
{category, push}`, security locked) + `LockScreenAmounts` (`/api/v1/mobile/preferences {show_amounts}`).
  Keys `orgKey(org, "notifications", "list" | "preferences" | "unread-count")`; the list seeds the bell.
- **Search** (`@/features/search`, `/search`): `GET /o/{org}/search?q=` debounced 250 ms (≥ 2 characters),
  groups journals / accounts / contacts / invoices / bills / other / settings (`groupResults`), locked
  results never open, recent searches per person + organisation (encrypted MMKV `numo9.search-recents`,
  purged at sign-out), offline → field disabled with "Search needs a connection".
- **Settings** (`@/features/settings`, `/settings` from More and from the organisation sheet): language
  (`setLanguage` + `PATCH /api/v1/me {locale}`), `AppLockSettings`, `PrivacyModeSwitch`, lock-screen
  amounts, notification types, support / privacy links (remote config `urls`), sign out (confirm;
  the sign-out hooks purge the cache, queue, organisation and recents), sign out of all devices
  (`signOutOtherDevices`: `DELETE /api/v1/mobile/devices/{id}` for every other device, then this one;
  web browser sessions are ended on the web), **Delete my account** (`/settings/delete-account`,
  `POST /api/v1/support/account-deletion` → support ticket + confirmation email; web page
  `/account/delete` for the Play listing).
- **Organisation state** (`@/entitlements`): `useOrgState()` → `normal | read_only | grace | demo` from
  the entitlements bootstrap (+ a read-only 402); `OrgStateBanner` under the tab header and above every
  `moreScreen`, `DemoWatermark` over the tab content. **`useWriteGuard(feature?)`** →
  `{ allowed, blockedBy, disabledReason, guard }` combines online + not read-only + the product in the
  package: use it instead of `useOnlineAction()` for every owner write button.
  `EntitlementsProvider` is mounted once in `AppProviders` (Y-02-T45).
- **402 UI**: `GatedCard` / `GatedScreen` / `QueryErrorView` never link to the web packages page (store
  rules A8 / G7) — the product's name and "Ask your organisation's owner to add it.".
- **Limited roles** (`@/features/shell`): `tabsForRole(experience, role, permissions)` — with
  `GET /o/{org}/my-permissions` each tab of `TAB_PERMISSIONS` needs one of its keys (Sales clerk: Home,
  Sales, Capture, More; Purchasing: Home, Capture, Approvals, More); unknown → the role's defaults.
  `useCan()(key)` for action visibility (true while unknown).
- **Push → cache** (`@/push`, `usePushCacheSync` in `PushRuntime`): `PUSH_INVALIDATIONS` — `invoice.revised`
  → `invoices`, `sales`, `mobile/home`, `mobile/needs-you`; `payment.received` → + `payments`;
  `bill.approved` → `bills`, `approvals`, …; leave decisions → `me/employee/leave`. Applied on receive,
  tap, and the tray when the app returns to the foreground. **Feature screens: key your queries with
  these first parts** (`orgKey(org, "invoices", id)`…); `payment.received` also refreshes `contacts`
  and `banking`. `src/push/__tests__/screenKeys.test.tsx` proves the keys on the real Sales,
  Approvals, Home and Needs-you screens.
- **Write guards in use**: spend / receive (`accounting.banking.write`), invoice save / revise
  (`accounting.sales_invoices.write`), approve & send (`…sales_invoices.approve` for a draft), bill
  and claim decisions (`APPROVE_FEATURE[kind]` from `src/features/approvals/api.ts`), reorder PO.
- **Receipt photo of a claim** (`@/features/expenses`): the default `ReceiptCapture` is
  `sharedReceiptCapture` — the capture's `CaptureCamera` (one page, hosted by `ReceiptCameraHost`
  inside `ReceiptPhotoField`) and `processImage`; `setReceiptCapture()` replaces it (tests).
- **Review prompt** (`@/review`): `recordPositiveMoment("capture" | "approval")` — the OS prompt after the
  3rd capture or an approval, never in the first session, at most once per 90 days.
  Called by `queueCapture()` (every capture saved for sending) and `useDecision` (an approval).
- Jest: `src/test/setup/60-shell-defaults.ts` answers `/o/{org}/entitlements` and `/o/{org}/my-permissions`
  with 404 unless a test adds its own handler, and adds the notification tray
  (`setPresentedNotifications()` in `src/test/push-tray.ts`).
