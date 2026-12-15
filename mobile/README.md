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
