# ADR-0023: One role-aware Numo9 app per store — owners and employees in the same binary, the home and tabs chosen by the role in the active organisation

| | |
|---|---|
| **Status** | accepted |
| **Date** | 2026-12-16 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (decided 2026-12-16) |
| **Deliverable / task** | Y-01-T01 (the Phase 7 plan calls it "ADR-005"; repository numbering is sequential and ADR-0005 is already the partitioning decision, so it is ADR-0023). Implemented by Y-01-T02 (`mobile/app.config.ts`) and Y-04-T03 (EAS profiles). |

## Context and problem statement

Phase 7 ([plan](../phase_plans/Phase_7_Native_Mobile_Apps.md) §1.4 assumption 1) must ship an
owner experience (dashboard, invoices, approvals, capture, banking, taxes, loans, SKU analytics)
and an employee experience (pay stubs, T4/T4A slips, leave, expense claims, timesheets) on iOS
and Android. They can ship as **one app per store** whose home adapts to the role, or as **two
listings** ("Numo9" and "Numo9 Team") built from the same code. The choice fixes bundle ids,
store records (Y-04-T02), EAS profiles (Y-04-T03), review effort and the navigation shell, so it
has to be made before Y-01 builds the shell.

## Decision drivers

1. **Review and maintenance cost** — every listing needs its own copy, screenshots, privacy
   labels, data-safety form, review cycle and yearly target-API update (warranty, Agreement §12.1).
2. **People with both roles** — an owner who is also paid through Numo9 payroll, or an employee
   who approves bills, must not install two apps or sign in twice.
3. **One coherent product** — the gap analysis (plan §2, gap 51) answers Xero's split across
   separate main, expenses, documents and projects apps with one app.
4. **Least privilege** — an employee must never see owner data; the server enforces it (RBAC,
   employee-own-records scope) and the client must not suggest otherwise.
5. **App Review minimum functionality** (Apple 4.2) — a thin employee-only app risks rejection.

## Considered options

1. **One role-aware app per store** — bundle / application id `ca.numo9.app`; the role in the
   active organisation chooses the tab set.
2. **Two listings from one codebase** — `ca.numo9.app` (owners) and `ca.numo9.team` (employees)
   as EAS build flavours.
3. **Two separate codebases** — not seriously considered (doubles everything; listed for
   completeness).

## Decision outcome

**Chosen option:** "One role-aware app per store" (1), because it meets drivers 1, 2, 3 and 5 at
half the store cost of option 2, and driver 4 is met by the server whichever option is chosen.

- **Identifiers:** `ca.numo9.app` for the store build; `ca.numo9.app.dev` and
  `ca.numo9.app.preview` for the development client and preview builds, selected by
  `APP_VARIANT` (`mobile/app.config.ts`, `BUNDLE_IDS`), so all three install side by side.
- **Owner experience** — roles Owner, Admin, Sales, Purchasing (and any other non-employee
  organisation role): tabs **Home, Sales, Capture, Approvals, More**. Actions a limited role
  cannot perform are disabled with the reason, as on the web (plan §3.1 principle 4).
- **Employee experience** — role Employee: tabs **Home, Pay, Requests, Time**; profile behind the
  header avatar.
- **Both** — a person with an employee record *and* an organisation role in the active
  organisation gets a **role switcher** in the header; the last choice is remembered per
  organisation. Switching organisation re-evaluates the role.
- The role comes from the server (`/api/v1/me` memberships); the client never derives
  permissions on its own and every request is still checked server-side (cross-org → 404,
  employee → own records only).

### Consequences

- Good: one listing per store, one review, one set of screenshots per language, one privacy
  manifest and data-safety form to keep true.
- Good: people with both roles use one sign-in, one biometric unlock and one push token.
- Good: the employee experience benefits from the owner app's review history (4.2 risk removed).
- Bad: the binary carries both experiences (larger download); mitigated by route-level code
  splitting in Expo Router and Hermes bytecode — measured by the Y-01 cold-start budget.
- Bad: store copy and screenshots must explain two audiences; handled by the Y-04-T10 copy
  ("for owners and their employees") and separate EN/FR screenshot sets per experience (Y-04-T11).
- Bad: if the client later wants a separate "Team" listing, option 2 remains possible with an
  extra `APP_VARIANT` / EAS profile and a new store record — no code split is required.

### Confirmation

- `mobile/app.config.ts` exports `BUNDLE_IDS`; a Jest test of the config asserts the three ids.
- Navigation-shell tests (Y-01) render the owner tabs for Owner/Admin/Sales/Purchasing, the
  employee tabs for Employee and the switcher for both.
- The tenant sweep through the mobile client (Y-01) proves the server, not the shell, protects
  data.

## Pros and cons of the options

### Option 1 — one role-aware app (chosen)

- Good, because store, review and maintenance work is done once per platform.
- Good, because dual-role people need nothing extra.
- Bad, because the shell must handle role changes at run time (organisation switch, role revoked
  on the web) — covered by re-fetching `/me` on switch and on a 403.

### Option 2 — two listings from one codebase

- Good, because each listing speaks to one audience and the employee binary is smaller.
- Bad, because every store task (Y-04-T02…T22) doubles, and a dual-role person needs both apps.

### Option 3 — two codebases

- Bad, because it doubles code, tests and reviews for no user benefit.

## More information

- Plan: [Phase 7 — Native Mobile Apps](../phase_plans/Phase_7_Native_Mobile_Apps.md) §1.4, §3.2.
- Related: [ADR-0024](0024-mobile-online-only-policy.md) (the app needs a connection),
  [ADR-0025](0025-mobile-ota-update-policy.md) (over-the-air updates).
- Revisit if the client asks for a separate employee listing or if employee-only organisations
  become the majority of installs.
