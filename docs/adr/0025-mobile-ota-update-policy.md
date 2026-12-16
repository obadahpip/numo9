# ADR-0025: Over-the-air updates — EAS Update, one update stream per store release (runtime version = app version), staged 10 % → 100 %, rollback by republishing the previous update, JavaScript and assets only

| | |
|---|---|
| **Status** | accepted |
| **Date** | 2026-12-16 |
| **Deciders** | Obadah Abu Odeh — project lead (delegated the choice to the delivery team on 2026-12-16 and accepted this record) |
| **Deliverable / task** | Y-01-T01 (the Phase 7 plan calls it "ADR-007"; repository numbering is sequential, so it is ADR-0025). Implemented by Y-04-T03 (`mobile/eas.json` channels), Y-04-T16/T17 (pipeline, versioning) and Y-04-T18 (staging drill); commands in the [release runbook](../mobile/release-runbook.md#ota-updates). |

## Context and problem statement

A JavaScript-only defect found after a store release (a wrong label, a crash in one screen, a
broken French string) should not wait one to three days for App Review. Expo apps can download a
new JavaScript bundle and assets at start ("over-the-air", OTA). Both stores allow this only within
limits: Apple App Review Guideline 2.5.2 and the interpreted-code clause of the Apple Developer
Program License Agreement (downloaded code may not change the app's primary purpose or add
features that would need review) and Google Play's Device and Network Abuse policy (an app may
not update itself outside Play except for code run in a virtual machine or interpreter, such as
JavaScript). The plan (§4, Y-04-T18) asks for an OTA policy; the project lead delegated the
choice to the delivery team. The decision must say which service, how updates are kept compatible
with the native binary, how they reach users, how they are rolled back, and what may never be
shipped this way.

## Decision drivers

1. **Store compliance** — nothing that needs review (new permission, new purpose, new native
   code, payments) may reach users without review.
2. **Compatibility** — an update must never run on a binary whose native modules it does not
   match (crash at start).
3. **Blast radius** — a bad update reaches a small share of users first and is reversible in
   minutes.
4. **Accountability** — production updates follow the same authorisation as store releases
   (Plan §5.4: nothing reaches production without the project lead).
5. **Low cost and few moving parts** — the client already pays for EAS Build / Submit (Y-04-T03).

## Considered options

1. **EAS Update** with the `appVersion` runtime-version policy, per-update staged rollout.
2. **Self-hosted Expo Updates protocol server** (e.g. on the Hetzner stack) with the same policy.
3. **No OTA** — every fix goes through the stores.

## Decision outcome

**Chosen option:** "EAS Update" (1): it is built into the Expo SDK already pinned
(`expo-updates` 58), needs no server of our own, supports percentage rollouts and republishing,
and keeps the build and update tooling in one account owned by the client. Option 2 adds a
service to operate and secure for no user benefit; option 3 leaves users on a crashing release
for days.

### Policy

- **Channels** — one per build profile: `development`, `preview`, `production`
  (`mobile/eas.json`). A build listens to its profile's channel only.
- **One update stream per store release** — `runtimeVersion: { policy: "appVersion" }` in
  `mobile/app.config.ts`. Every store release `X.Y.Z` is its own runtime; an update published for
  `1.2.0` reaches only `1.2.0` binaries, never `1.1.x` or `1.3.0`. A new native build always gets a
  new version (Y-04-T17), so a native change can never be paired with an old bundle.
- **What OTA may change** — JavaScript and bundled assets only: bug fixes, copy and translation
  fixes, layout fixes, feature-flag defaults. **Never**: native modules or config plugins,
  permissions or usage descriptions, entitlements, the app's purpose, payment flows, data
  collection (privacy labels / data safety must stay true), minimum OS. Any of these needs a new
  store version. The rule is checked in review (the `mobile-ota` pull-request checklist in the
  [release runbook](../mobile/release-runbook.md#ota-updates)) and by the runtime version: a change to
  `app.config.ts` or native dependencies requires a version bump.
- **Staged rollout** — production updates are published at **10 %**; after at least 2 hours with
  crash-free sessions ≥ 99 % and no new error group in Sentry for that update, they are raised to
  **100 %**. Preview updates go straight to 100 %.
- **Rollback** — **republish the previous update group** on the channel (or, if no earlier update
  exists for the runtime, roll back to the embedded bundle). The faulty update is never edited in
  place.
- **Authorisation** — production publishes and rollouts beyond 10 % are run by, or approved in
  writing by, the project lead; each is logged in the release log with the update group id.
- **Client behaviour** — the app checks for an update at cold start (`checkAutomatically:
  ON_LOAD`), downloads in the background with `fallbackToCacheTimeout: 0` (start never waits) and
  applies it on the next cold start. Update ids and the runtime version are attached to Sentry
  events (Y-01 telemetry) so release health is per update.

### Consequences

- Good: JS-only hotfixes reach 10 % of users within minutes and everyone within hours, without
  review, and are reversible with one command.
- Good: the runtime-version policy makes mismatched native/JS combinations impossible.
- Bad: a fix that needs native code still waits for review; the
  [rejection playbook](../mobile/rejection-playbook.md) and same-day resubmission cover that path.
- Bad: EAS Update has usage-based pricing above the free tier; the monthly active-update volume
  of a B2B app in Canada is expected to stay small and is visible in the client's Expo account.

### Confirmation

- `mobile/app.config.ts` sets `runtimeVersion.policy = "appVersion"` and `updates` behaviour;
  `src/__tests__/app-config.test.ts` asserts it.
- `mobile/eas.json` declares one channel per profile; the release workflow builds production
  with the `production` channel.
- Y-04-T18: `mobile/scripts/ota.mjs` (publish / rollout / rollback, dry run by default, refuses a
  production publish whose native fingerprint differs from the release tag or that starts above
  10 %) and the in-app foreground check with the "Update ready — Restart" snackbar
  (`mobile/src/updates`), tested by `scripts/__tests__/ota.test.ts` and
  `src/updates/__tests__/updateCheck.test.tsx`.
- Y-04-T18 staging drill: publish to 10 %, raise to 100 %, roll back — recorded in the release log.

## Pros and cons of the options

### Option 1 — EAS Update (chosen)

- Good, because it is part of the pinned SDK and the client's Expo account.
- Good, because rollout percentage and republish are first-class commands.
- Bad, because it is a hosted service outside Canada; updates contain only the app bundle and
  assets (no personal data), so PIPEDA residency is not engaged.

### Option 2 — self-hosted updates server

- Good, because bundles stay on our servers.
- Bad, because it is one more public service to run, sign and monitor, and the rollout logic
  would be ours to write.

### Option 3 — no OTA

- Good, because every change is reviewed.
- Bad, because a one-line crash fix waits for review while users crash.

## More information

- Expo documentation: runtime versions, EAS Update rollouts, republishing.
- Related: [ADR-0023](0023-one-role-aware-mobile-app.md), [ADR-0024](0024-mobile-online-only-policy.md).
- Revisit if Expo changes EAS Update pricing or terms, or if a store changes its interpreted-code
  rules (store policy watch in the release runbook).
