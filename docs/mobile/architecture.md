# Mobile app architecture

Y-01-T40 · Deliverable Y-01. How the Numo9 app for iOS and Android (`mobile/`) is built: its
layers, the order of its providers, how it talks to the API, signs in, caches, sends, links,
notifies and protects data. This page is the map; the module-by-module reference (every export,
option and test helper) is the mobile README —
[`mobile/README.md`](https://github.com/obadahpip/numo9/blob/main/mobile/README.md) — and the
decisions are ADRs [0023](../adr/0023-one-role-aware-mobile-app.md) (one role-aware app),
[0024](../adr/0024-mobile-online-only-policy.md) (the app needs a connection) and
[0025](../adr/0025-mobile-ota-update-policy.md) (over-the-air updates). To run the app, see the
[developer setup](developer-setup.md).

## At a glance

| | |
|---|---|
| Runtime | Expo SDK 58 (managed workflow, prebuild by EAS), React Native 0.88, React 19, Hermes |
| Language | TypeScript strict — no `any`, no `@ts-ignore`; path alias `@/` = `mobile/src/` |
| Navigation | Expo Router (file routes in `mobile/app/`), native stack + bottom tabs |
| Server state | TanStack Query 5; encrypted MMKV persistence (speed cache only) |
| Local state | zustand (organisation, shell preferences, session) |
| API | `openapi-fetch` typed from the internal OpenAPI document (`/api/v1/*`, the web app's API) |
| Strings | i18next + ICU, catalogues exported from the web's `frontend/messages` (en-CA, fr-CA) |
| One app, two experiences | Owner (Home, Sales, Capture, Approvals, More) and employee (Home, Pay, Requests, Time); a person with both roles switches in the header (ADR-0023) |
| Bundle ids | `ca.numo9.app` (production), `.preview`, `.dev` — from `APP_VARIANT` (`app.config.ts`) |

## Layers

The app is cut in three layers. Dependencies point **down** only: a feature never imports another
feature's internals (shared pieces move to a platform module or `@/ui`), and platform modules
never import features.

```mermaid
flowchart TB
  subgraph Routes["app/ — Expo Router routes (one line each)"]
    R1["(owner)/home.tsx · (employee)/pay.tsx · invoices/[id].tsx · …"]
  end
  subgraph Features["src/features/(area) — screens, hooks, view-models"]
    F1[home] --- F2[sales] --- F3[capture] --- F4[approvals] --- F5[more · taxes · loans · inventory]
    F6[pay] --- F7[requests] --- F8[time] --- F9[profile · settings · search · notifications]
  end
  subgraph Shell["src/shell + src/features/shell — providers, navigator, experiences, tabs, header"]
  end
  subgraph Platform["Platform modules"]
    P1["@/api · @/errors"] --- P2["@/auth · @/state"] --- P3["@/query · @/storage · @/queue · @/net"]
    P4["@/push · @/links"] --- P5["@/privacy · @/telemetry"] --- P6["@/config · @/entitlements · @/updates"]
  end
  subgraph DS["Design system"]
    D1["@/ui — Button, ListRow, Sheet, AmountText…"] --- D2["@/theme — tokens, Text, ThemeProvider"] --- D3["@/i18n · @/format"]
  end
  Routes --> Features --> Shell --> Platform --> DS
  Features --> Platform
  Features --> DS
```

| Layer | Folder | Rule |
|---|---|---|
| Routes | `mobile/app/` | Thin: a route file re-exports a screen from `src/features/<area>/`. Record routes are registered in `RECORD_SCREENS` (`src/shell/RootNavigator.tsx`) — protected and titled |
| Features | `mobile/src/features/<area>/` | Screens, their queries and mutations, view-models and tests. Business rules stay on the server: totals, tax, revisions, limits and statuses come from the API; the app shows previews only |
| Shell | `mobile/src/shell/`, `mobile/src/features/shell/` | `AppProviders`, `RootNavigator` / `SessionRouter`, experiences, tabs, header, organisation and role switchers |
| Platform | `mobile/src/<module>/` | One concern each (below); a feature uses them through their barrel (`@/queue`, `@/net`…) |
| Design system | `mobile/src/ui/`, `src/theme/`, `src/i18n/`, `src/format/` | Every screen is built from `@/ui`; tokens are generated from `packages/ui/tokens/tokens.json` (the web's) |

## Providers and their order

`app/_layout.tsx` calls `initTelemetry()` and `installSessionLayers()` at module scope, then renders
`<AppProviders><RootNavigator /></AppProviders>` (`src/shell/AppProviders.tsx`). The order is
deliberate:

```mermaid
flowchart TB
  A["I18nProvider (profile language)"] --> B[ThemeProvider]
  B --> C["AppErrorBoundary (reset → query cache)"]
  C --> D["RemoteConfigProvider → ForcedUpdateGate"]
  D --> E["PrivacyModeProvider → PrivacyShield"]
  E --> F["SessionProvider (keychain restore, app lock)"]
  F --> G["QueryProvider (encrypted speed cache) + QueueRuntime"]
  G --> H["ApiProvider + SessionBridge → EntitlementsProvider"]
  H --> I["SnackbarProvider (+ UpdateRuntime) → ShellProvider"]
  I --> J["RootNavigator → SessionRouter → tabs / record screens"]
```

| Provider | Why it sits there |
|---|---|
| `I18nProvider`, `ThemeProvider` | Outside the error boundary, so the crash screen is translated and themed |
| `AppErrorBoundary` | Catches render errors: `CrashScreen` with a support reference; API errors thrown in render show their own state |
| `RemoteConfigProvider` → `ForcedUpdateGate` | Before sign-in: the config endpoint needs no authentication, and a version below the minimum must be stopped before anything else loads |
| `PrivacyModeProvider` → `PrivacyShield` | The shield covers everything below it in the app switcher |
| `SessionProvider` | Restores the session from the keychain; app lock on `AppState` |
| `QueryProvider` + `QueueRuntime` | The cache needs the signed-in person (query keys carry them); the send queue flushes on start, foreground and reconnect |
| `ApiProvider` + `SessionBridge` → `EntitlementsProvider` | The API client with the session's tokens and the active organisation; entitlements loaded once for every screen |
| `SnackbarProvider` → `ShellProvider` | Messages, OTA "ready" banner, then organisations, experience and tabs |

## API client and errors

- **Contract.** The app calls the internal API `/api/v1/*` described by
  `docs/api/openapi-internal-v1.json`; `mobile/src/api/schema.d.ts` is generated from it
  (`pnpm api:gen`, drift checked in CI by `pnpm api:check`). Never hand-edit either file.
- **Client.** `createApiClient({ tokens, activeOrg })` — openapi-fetch with the headers
  `Authorization: Bearer`, `X-Numo9-Org` (only when it agrees with an `/o/{org}/` URL),
  `X-Request-ID` (`mob-…`, shown to people as the support reference), `X-Client`
  (`numo9-mobile/1.0.0 (ios 18.2)`) and an `Idempotency-Key` on every write. Screens get it with
  `useApi()` from `@/shell`.
- **Errors.** `unwrap(api.GET(…))` returns the data or throws a typed `ApiError`:
  `ValidationError` (400, field paths), one silent refresh then `UnauthenticatedError` (401),
  `GatedError` (402, product or read-only), `PermissionError` (403), `NotFoundError` (404),
  `ConflictError` (409, latest version), `RateLimitedError` (429 after two waits),
  `RetryableError` (5xx and network). `QueryErrorView` / `renderApiError` (`@/errors`) is the one
  place that turns them into screens: gated card, permission, not found, or an error state with
  cause, fix, **Try again** and the reference.

```mermaid
sequenceDiagram
  participant S as Screen (useQuery)
  participant C as API client
  participant T as TokenProvider
  participant B as Backend /api/v1
  S->>C: GET /api/v1/o/{org}/invoices/{id}
  C->>T: access token (refresh first if expired)
  C->>B: Bearer, X-Numo9-Org, X-Request-ID, X-Client
  alt 401
    C->>T: refresh once (single flight), retry
  end
  B-->>C: 200 JSON · or error body {detail, code}
  C-->>S: data · or typed ApiError
  S->>S: QueryErrorView → gated / permission / not found / error + Ref
```

## Sign-in, tokens and app lock

- **Native sign-in only** — `POST /oauth/token/` with `grant_type=password`,
  `client_id=numo9-mobile`, `scope=mobile`, plus `otp` when two-factor is on. The client allows
  only the `password` and `refresh_token` grants (no PKCE redirect). Errors carry Numo9's codes
  (`auth.mfa_required`, `auth.account_locked`…).
- **Tokens** — the refresh token, installation id and device id live in the **keychain only**
  (expo-secure-store, `AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY`); the access token stays in memory.
  Refresh rotates the token; reusing an old one revokes the whole sign-in.
- **Device registration** — after sign-in the app registers the installation
  (`POST /api/v1/mobile/devices`); sign-out deletes it, which revokes every token of that sign-in.
- **Session states** — `restoring` → `signedOut` / `needsTwoFactor` / `locked` / `signedIn`;
  `SessionRouter` routes on them.
- **Biometric unlock and app lock** — offered once after a full sign-in; a change to the phone's
  enrolled biometrics turns it off and asks for the Numo9 password. With biometric unlock on, the
  app locks on a cold start and after 1, 5 (default) or 15 minutes in the background.

## Cache, send queue and the online-only policy (ADR-0024)

The app **needs a connection**. Offline, each tab shows a full-screen "You're offline" state with
the number of items waiting to send and **Try again**. Two local stores exist, each for one job:

| Store | What it is for | What it is not |
|---|---|---|
| **Speed cache** (`@/query`, encrypted MMKV `numo9.query-cache`, 24 h, dropped on a new app version) | Instant start: the last answer shows at once with "Updated 10:42", then refreshes | Not an offline mode; never shown as current when the server can't be reached |
| **Send queue** (`@/queue`, encrypted MMKV `numo9.send-queue`) | Work already submitted — receipt uploads, expense / leave / invoice drafts, timesheet entries — survives a dropped connection or an app kill and is sent once | Not a way to approve, post, send or pay offline |

- Query keys always carry the person and the organisation (`orgKey(org, …)`), so nothing of one
  organisation is ever shown in another. `purgeAll()` at sign-out, `purgeOrg(org)` when access is
  removed.
- Each queued job has its own `Idempotency-Key`, created once and reused on every retry, so the
  server never creates a duplicate. Retries back off from 2 s to 5 min (8 attempts), on reconnect,
  on foreground and from a background task.
- **Ledger actions are online-only**: approve, post, send, pay, submit a revision. Their buttons
  use `useOnlineAction()` / `useWriteGuard()` and read "Needs connection" while offline; nothing
  is queued.

```mermaid
stateDiagram-v2
  [*] --> pending: enqueue(type, org, payload) · new Idempotency-Key
  pending --> sending: online (start, foreground, reconnect, timer, background task)
  sending --> done: 2xx
  sending --> pending: network / 5xx / 429 / 401 → backoff 2 s … 5 min
  sending --> failed: other 4xx · 8 attempts used
  failed --> pending: person taps Try again (same key)
  done --> [*]
```

## Push notifications

- Permission is asked **after** the person's first approval or capture, never at launch
  (`requestPushPermissionAfter`). The Expo push token is registered with the device
  (`POST /api/v1/mobile/devices`).
- A notification carries `{ link, tag, event, organisation }`. In the foreground it shows as an
  in-app banner with **Open**; a tap (warm or cold start) goes through the link router below.
- `PUSH_INVALIDATIONS` refreshes the affected queries when a push arrives (for example
  `invoice.revised` → invoices, sales, home, needs-you). Lock-screen amounts are hidden unless the
  person turns **Show amounts on the lock screen** on.

## Deep links and universal links

`parseRecordLink(url)` (`@/links`) accepts `numo9://org/<org>/<kind>/<id>`,
`https://app.numo9.ca/org/…` and the web app's own record URLs (`/o/<org>/sales/invoices/<id>`…).
A link to another organisation asks **Switch to <organisation>?** first; one the person can't
open shows "Not found in this organisation" — never data. iOS associated domains and Android App
Links are served by the web host (`/.well-known/apple-app-site-association`,
`/.well-known/assetlinks.json`).

## Privacy

- **Privacy mode** — amounts shown as dots (`AmountText` follows it); a long press, or the screen
  reader's "Show amount" action, reveals one amount for 10 seconds.
- **App switcher shield** — the app is covered while inactive or in the background.
- **Screen capture blocked** on pay stubs, T4 / T4A slips, SIN and bank details.
- The store privacy answers and data inventory are in [privacy declarations](privacy-declarations.md).

## Telemetry

Sentry React Native (errors, performance, release health) — off without a DSN. Every event is
scrubbed before it leaves the phone: amounts, emails, phone numbers, SIN, bank and card numbers,
postal codes, tokens and URL query strings are removed; the user is a hash. An API error is sent as
`"<Name> <status> <code>"` with its request id, never its message.

## Remote config, forced update and kill-switches

`GET /api/v1/mobile/config` (no authentication) returns the minimum supported version per
platform, feature flags and support / privacy / status links. The last good answer is cached, so
the minimum and the kill-switches apply at the next start before the network answers. A flag that
is absent is **on**; `false` turns a feature off ("Temporarily unavailable").

## Entitlements and organisation state

`GET /api/v1/o/{org}/entitlements`, loaded once per organisation, says which products the package
includes and whether the organisation is **normal, read-only, in grace or a demo**.
`useEntitlement(feature)` gates a screen; `useWriteGuard(feature)` combines **online + not
read-only + in the package** for every owner write button. A 402 during the session hides that
product's write buttons at once. Store rules: the app never offers a purchase or links to the web
billing page — a gated card names the product and says to ask the organisation's owner.

## Tenant sweep and the endpoint manifest

`mobile/src/api/endpoints.manifest.json` lists **every** endpoint the app calls (method, path,
scope and the kind of each id). A Jest gate fails when the code calls a path missing from it. The
backend sweep (`backend/tests/test_mobile_tenant_sweep.py`, every pull request) and the staging
script (`mobile/scripts/tenant-sweep.ts`) call each endpoint as a member of organisation 1 with
organisation 2's ids and expect a refusal. Details: [tenant sweep](tenant-sweep.md).

## Accessibility

Every touchable has a role and a label (and a hint or state where useful), a target of at least
44 pt, text that follows the phone's size up to 200 % without truncating headings or amounts,
amounts read in words, headings for screen-reader navigation, and no animation when the phone asks
for reduced motion. `src/__tests__/a11y-owner.test.tsx` and `a11y-employee.test.tsx` audit every
screen in English and French at 100 % and 200 %; the device walkthrough is in
[accessibility walkthrough](a11y-walkthrough.md).

## Over-the-air updates and releases

EAS Update with one channel per release, staged 10 % → 100 %, rollback by republishing the
previous update; JavaScript and assets only (ADR-0025). Versioning and store releases:
[versioning policy](versioning.md), [release runbook](release-runbook.md).
