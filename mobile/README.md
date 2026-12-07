# mobile — Numo9 native apps (placeholder)

This pnpm workspace exists so CI paths and workspace commands include `mobile/` from Phase 0 (S-01-T05).

- No Expo project, dependencies, bundle identifiers or store credentials exist yet.
- Phase 7 (Y-01) initialises the Expo managed-workflow app here and pins the Expo SDK in `package.json`.
- `build`, `typecheck` and `test` scripts are no-op placeholders that succeed.
- Release tags for mobile are reserved as `mobile-vX.Y.Z`.

Install every workspace from the repository root with `pnpm install` (or `pnpm install --frozen-lockfile` in CI).
Note: `pnpm -w install` succeeds but installs only the workspace root's own dependencies.

## Localisation contract (X-01-T25)

- `locales/en-CA.json`, `locales/fr-CA.json` — exported from `frontend/messages` (same keys, ICU
  MessageFormat) for the namespaces in `i18n.config.json`: `python3 ../scripts/i18n/export_mobile.py`
  (`--check` in CI). Never edit them by hand; translate in the web catalogues / the TMS.
- `src/i18n/contract.ts` — language = profile `locale` (`GET /api/v1/me`) → device languages
  (expo-localization `getLocales()`) → en-CA; i18next resources; formats with `@numo9/i18n-format`;
  missing message → English, reported like the web app. `pnpm --filter @numo9/mobile test` runs its
  tests (Node test runner).
- The fr-CA missing-key report and release gate cover these catalogues (surface `mobile`).
