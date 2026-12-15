# ADR-0024: The Numo9 app needs a connection — no offline mode; a speed cache for instant start and a persistent send queue so nothing is lost when the connection drops

| | |
|---|---|
| **Status** | accepted |
| **Date** | 2026-12-16 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (decided 2026-12-16) |
| **Deliverable / task** | Y-01-T01 (the Phase 7 plan calls it "ADR-006"; repository numbering is sequential, so it is ADR-0024). Constrains the Y-01 query cache, write queue and network layers and every Y-02 / Y-03 screen. |

## Context and problem statement

The Phase 7 plan (§1.2 rule 5, §1.4 assumption 6) proposed an offline policy that queues
captures and drafts while showing a read cache of the last synced data. The project lead has
decided that the app **does not run offline**: Numo9 is an accounting system whose numbers are
computed on the server (totals, tax, revisions, approval limits, entitlements), and a screen that
shows yesterday's numbers as if they were current is a correctness risk (plan §1.2 question 6:
"stale cache shows an old revision 101 instead of 101-1"; "approving a bill offline that was
already approved"). What remains to decide is how the app behaves when there is no connection
and what the local cache and the queue are still for.

## Decision drivers

1. **One truth** — the server is the only source of totals, tax, revisions, limits and status;
   the app never presents stale data as current and never decides a ledger outcome.
2. **Nothing typed or photographed is lost** — a receipt photo, an upload or a draft in flight
   when the train enters a tunnel must still arrive, once.
3. **Fast start** — the home screen appears from cache within the 300 ms budget (plan §3.1
   principle 12) and then refreshes.
4. **Honest states** — the user always knows whether the app is connected and what is waiting
   (plan §3.1 principle 5).
5. **Less to build and test** — no conflict resolution, no offline editing UI, no sync engine.

## Considered options

1. **Online-only with a speed cache and a send queue** — offline shows a full-screen state; the
   cache only speeds up start; the queue only protects work already submitted.
2. **Offline drafts and captures** (the plan's proposal) — browse cached data and create
   captures / drafts offline; sync later.
3. **Full offline-first** — local database, edits offline, conflict resolution on sync.

## Decision outcome

**Chosen option:** "Online-only with a speed cache and a send queue" (1), decided by the project
lead; it meets drivers 1, 4 and 5 completely and 2 and 3 with the two narrow mechanisms below.

### Behaviour without a connection

- When the device has no usable connection (NetInfo reports offline, or requests fail with a
  network error), the app shows a **full-screen "You're offline" state** over the current tab:
  what happened, the **count of items waiting to send** (from the queue) and a **Retry** button.
  There is no browsing of cached screens while offline.
- When the connection returns the state disappears, queries refetch and the queue flushes.

### The encrypted query cache is a speed cache, not an offline mode

- TanStack Query persists to an encrypted MMKV instance (key in expo-secure-store) so the home
  screen and lists render instantly at start with an **"Updated 10:42"** label, then refresh.
- Cached data is shown only while the app is online and refreshing; it is never the basis of an
  action (every action re-reads or is validated by the server) and is purged on sign out and on
  organisation access loss.

### The persistent write queue exists only so nothing is lost

- Jobs: **captures (receipt / bill photos, PDFs), uploads, drafts (invoice, expense claim, leave)
  and timesheet entries** that the user has already submitted.
- Each job is persisted before the first attempt, carries an **idempotency key** generated once
  per job (sent as `Idempotency-Key`, W-01), retries with exponential backoff and jitter, and
  flushes on reconnect and on app start. A job is removed only after a 2xx or a definitive 4xx
  (shown to the user with the reason); it is **never duplicated** — a retry after a lost
  response returns the original result from the server's idempotency store.
- The queue never holds a ledger-affecting action.

### Online-only actions

- **Approve, post, send, pay and submit revision** (and any other ledger-affecting confirmation)
  require a connection and a fresh server state at the moment of confirming. Without one the
  button shows "Needs connection" and nothing is queued.

### "Download for offline" of a PDF

- Means **save the file on the device** (Files / Downloads) or hand it to the share sheet
  (pay stub, T4 slip, invoice PDF). The app does not keep an in-app offline library.

### Consequences

- Good: no stale-number risk; revision 101-1 is always what the user sees after refresh.
- Good: no conflict-resolution or offline-editing code; fewer states per screen to test.
- Good: captures and drafts survive dropped connections and app kills, once, thanks to
  idempotency keys.
- Bad: users with no signal cannot look anything up in the app. Mitigated by saving PDFs to the
  device and by the fast reconnect path (Retry, auto-refresh).
- Bad: the plan's wording "offline queue" and "offline cache" must be read as above; the Y-01
  task rows that mention offline browsing are implemented as this ADR says.

### Confirmation

- Jest / RNTL tests with NetInfo mocked offline: every tab shows the offline state with the
  queue count and Retry; ledger actions render "Needs connection"; no request is queued for them.
- Queue tests: persistence across a restart, backoff, one idempotency key per job, a replayed
  job after a lost response is not duplicated (MSW returns the stored response).
- Cache tests: "Updated hh:mm" label, purge on sign out.

## Pros and cons of the options

### Option 1 — online-only, speed cache, send queue (chosen)

- Good, because the server stays the single source of truth with no exceptions.
- Bad, because no offline browsing.

### Option 2 — offline drafts and captures

- Good, because some work can start with no signal.
- Bad, because it shows stale data as browsable and needs draft-merge rules.

### Option 3 — full offline-first

- Bad, because accounting edits offline need conflict resolution against posted, revised and
  filed records — out of proportion and risky.

## More information

- Plan: [Phase 7](../phase_plans/Phase_7_Native_Mobile_Apps.md) §1.2, §1.4, §3.1.
- Related: [ADR-0023](0023-one-role-aware-mobile-app.md), [ADR-0025](0025-mobile-ota-update-policy.md),
  [ADR-0019](0019-public-api-versioning-and-webhooks.md) (Idempotency-Key).
- Revisit only on a client request for offline field work, with its own estimate.
