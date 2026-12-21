# Z-02 enterprise design system — QA report

Branch `feature/Z-02-enterprise-design-tokens`. Covers the token set (T01), the shell (T02), the
page templates (T03), the module pass (T04), responsive and secondary environments (T05),
table scrolling (T06) and auth, page descriptions and CSP (T07).

## Method

- Production build (`next build`) served with `next start`, Django on gunicorn, Postgres 16 and
  Redis, seeded with `manage.py seed_review_account` (the App Review demo organisation).
- Signed in as the demo owner, Playwright (Chrome) loaded every static app route — **187
  routes** — at **1440 × 900, 768 × 1024 and 390 × 844** (561 page loads). Each load recorded
  the HTTP status, page errors, console errors, 5xx responses, a screenshot, and whether the
  document is wider than the viewport (with the element that causes it).
- Signed-out screenshots of `/login` and `/signup` at 1440 and 390.
- Unit and component tests (Vitest), TypeScript, ESLint, Prettier, i18n lint and the token
  contrast checks.

## Results

| Check | Result |
| --- | --- |
| Page loads | 561 / 561 returned 200 |
| Page errors (uncaught exceptions) | 0 |
| Server 5xx during the crawl | 0 |
| Horizontal overflow — 1440 | 0 pages (was 8) |
| Horizontal overflow — 768 | 0 pages (was 1) |
| Horizontal overflow — 390 | 0 pages (was 13) |
| CSP violations in the console | 0 (was 13 — dialog scroll lock and HR-document preview) |
| Token contrast (WCAG AA) | light 49/49, dark 48/48, website 20/20, mobile dark 48/48 |
| `@numo9/ui` tests | all pass except `docs.test` "embeds web-blocks/WebBlocks.stories" (fails on `main` too) |
| Frontend tests | 2 228 pass; failures listed below, none caused by Z-02 |

## Fixes made during QA

- **Desktop document editors (8 pages)**: an `sr-only` element in the line grid escaped its
  scroll container — the grid's scroller is now `relative`.
- **Scroll containers in general**: `overflow-x-auto` / `overflow-auto` elements are the
  containing block for absolutely placed children (base layer), so `sr-only` headers and input
  adornments scroll with their table instead of widening the page.
- **Tables**: 171 raw `<table>` elements (147 files) and the units catalogue sit in a horizontal
  scroll wrapper (`data-table-scroll`).
- **Form columns on phones**: `sm` is 360 px in this system, so `sm:grid-cols-3…6` and
  `sm:grid-cols-[2fr_1fr]` put three to six fields side by side on a phone; those now start at
  `md` (24 files). Registration rows use two columns until `xl`.
- **Grid and wrapping-flex items** may shrink below their content (`min-inline-size: 0`), and
  native selects and fieldsets never hold a column open at their longest option.
- **Developer reference**: long endpoint paths break instead of overflowing.
- **Skeletons** draw their default sizes with classes, not inline styles (CSP).
- **CSP nonce for client styles**: `StyleNonce` in the root layout hands the request nonce to
  webpack, so the dialog scroll lock's `<style>` is allowed; the HR-document preview frame
  gets the nonce on its stylesheet (`withStyleNonce`).
- **Phones**: the settings navigation is one scrolling row with the current page centred; the
  demo bar no longer takes a third of the screen; the sticky save bar respects the safe area;
  portal and console frames use logical (RTL-safe) spacing.
- **Auth pages**: canvas background, the N9 mark from the sidebar beside the wordmark, a
  restrained card and single-pixel notices.
- **Page descriptions**: the sentence under a page title matches `PageHeader` (14 px, muted,
  48 rem measure) on 100 screens.

## Known failures (not caused by Z-02)

- `payroll/runs/HoursStep.test.tsx` "keyboard: arrows, Enter edits hours…" — fails the same way
  on the untouched original source.
- `lint/no-work-screen-banners.test.ts` (frontend scan) — exceeds its own 30 s timeout on
  the QA machine; the design-system scan passes.
- `profile/DeleteAccountScreen.test.tsx` — belongs to pending, uncommitted account-deletion
  work.
- `documents/calculator.test.ts`, `sheets/engine/vectors.test.ts` — need backend fixture files
  that weren't in the QA copy.

## Console noise seen in QA (not UI defects)

- `ERR_TOO_MANY_REDIRECTS` on `/api/v1/o/<org>/assurance/` happens only when `/api` is proxied
  through Next rewrites (local); production Caddy sends `/api/v1/*` straight to Django.
- 404s: `/api/v1/platform/me` for non-staff users and the self-service `…/me` for an owner with
  no worker record (both by design); year-end slips/filings and CCA for years with no data.
- One 400 from `payroll/constants?date=…` and a 500 from `tax/resolve` (banking → receive) seen
  in an earlier pass — backend behaviour worth a look separately.
