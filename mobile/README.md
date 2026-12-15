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
