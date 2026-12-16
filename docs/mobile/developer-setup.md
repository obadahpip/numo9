# Mobile developer setup

Y-01-T40 · Deliverable Y-01. From a fresh clone to the Numo9 app running on a simulator against
your own local backend, then the tests — about **30 minutes** on a prepared machine (most of it is
the first `make up` and the first native build). How the app is built is in the
[architecture](architecture.md); every module's details are in
[`mobile/README.md`](https://github.com/obadahpip/numo9/blob/main/mobile/README.md).

## 0. What you need (once per machine)

| Tool | Version | Check |
|---|---|---|
| Git | any recent | `git --version` |
| Node.js | 22 or later (root `package.json` `engines`) | `node --version` |
| pnpm | the workspace's (via Corepack) | `corepack enable && pnpm --version` |
| Docker with Compose v2 | for the local backend stack | `docker compose version` |
| Python | 3.12 (only to run backend commands outside Docker, e.g. `pnpm api:gen`) | `python3.12 --version` |
| **iOS** (macOS only) | Xcode (current), an iOS simulator, CocoaPods via Xcode's tools | `xcrun simctl list devices` |
| **Android** | Android Studio, an emulator image (API 35+), `adb` on the `PATH` | `adb devices` |

You need one of the two simulators, not both. A physical phone works too (§4).

## 1. Clone and install (≈ 5 min)

```bash
git clone https://github.com/obadahpip/numo9.git && cd numo9
pnpm install                      # the whole workspace: frontend, mobile, packages/*
pre-commit install                # git hooks: prettier, lint-staged (ESLint + tsc), commitlint
```

Never run `npm install` or `yarn` in `mobile/`: the workspace lockfile (`pnpm-lock.yaml`) is the
only one, and new dependencies go through review (store privacy declarations depend on them).

## 2. Start the backend (≈ 10 min the first time)

```bash
make up                           # Postgres, Redis, MinIO, Mailpit, ClamAV, backend, worker, frontend
make ps                           # every service "healthy"
curl -s http://127.0.0.1:8000/healthz
```

The backend container runs the migrations at start (`manage.py migrate`), including the
`numo9-mobile` OAuth client the app signs in with (`numo9/mobile/migrations/0002_first_party_client`).
Emails (verification, invitations) land in Mailpit: <http://127.0.0.1:8025>.

### Accounts to sign in with

The quickest data set is the App Review demo organisation — an owner and an employee in one demo
organisation (the same seed the store reviewers use). Choose two local addresses and passwords
(they stay on your machine), export them, and run the seed inside the backend container:

```bash
export NUMO9_REVIEW_OWNER_EMAIL=owner@numo9.local NUMO9_REVIEW_EMPLOYEE_EMAIL=employee@numo9.local
read -rs NUMO9_REVIEW_OWNER_PASSWORD && export NUMO9_REVIEW_OWNER_PASSWORD      # type, Enter
read -rs NUMO9_REVIEW_EMPLOYEE_PASSWORD && export NUMO9_REVIEW_EMPLOYEE_PASSWORD
docker compose -f docker-compose.dev.yml exec -T \
  -e NUMO9_REVIEW_OWNER_EMAIL -e NUMO9_REVIEW_OWNER_PASSWORD \
  -e NUMO9_REVIEW_EMPLOYEE_EMAIL -e NUMO9_REVIEW_EMPLOYEE_PASSWORD \
  backend python manage.py seed_review_account
```

The command is idempotent (run it again to reset the demo data). For French data add the Montréal
demo: `docker compose -f docker-compose.dev.yml exec backend python manage.py seed_fr_demo --owner owner@numo9.local`.
To see the role switcher, sign in as a person who is both an organisation member (owner, admin…)
and linked to an employee record of the same organisation.

## 3. Run the app against the local backend (≈ 10 min the first time)

The app reads its API address from `EXPO_PUBLIC_API_BASE_URL` (else `extra.apiBaseUrl` in
`app.config.ts`, else the variant's default — `http://localhost:8000` for `development`).

### iOS simulator

```bash
cd mobile
export APP_VARIANT=development EXPO_PUBLIC_API_BASE_URL=http://localhost:8000
pnpm ios                          # first run: prebuild + native build of the dev client (ca.numo9.app.dev)
# later runs: pnpm start, then press i
```

### Android emulator

```bash
cd mobile
adb reverse tcp:8000 tcp:8000     # the emulator's localhost:8000 → your machine's backend
export APP_VARIANT=development EXPO_PUBLIC_API_BASE_URL=http://localhost:8000
pnpm android                      # first run: native build of the dev client
# later runs: pnpm start, then press a
```

Sign in with the owner account: you land on **Home** with the demo organisation's bank balances
and Needs you. Sign out (More › Settings › Sign out) and sign in as the employee: Home, Pay,
Requests, Time.

| Symptom | Fix |
|---|---|
| "You're offline" right after start | The app can't reach the backend: check `curl http://127.0.0.1:8000/healthz`, the `EXPO_PUBLIC_API_BASE_URL` value, and on Android `adb reverse` (it resets when the emulator restarts) |
| `400 Bad Request` / `DisallowedHost` in the backend log | You used another host name than `localhost`: add it to `DJANGO_ALLOWED_HOSTS` for the backend service, or use `adb reverse` + `localhost` |
| "Verify your email" | Open the link in Mailpit (<http://127.0.0.1:8025>), then **I've opened the link** |
| Metro shows an old bundle | `pnpm start --clear` |
| A native module is missing (red screen naming a module) | The dev client is older than the JavaScript: rebuild it (`pnpm ios` / `pnpm android`) |

## 4. On a physical phone (optional)

- **Android, USB**: turn on USB debugging, run `adb reverse tcp:8000 tcp:8000` and
  `adb reverse tcp:8081 tcp:8081` (Metro), then `pnpm android --device`.
- **iPhone**: `pnpm ios --device` (Xcode signing with your team). The dev stack binds its ports
  to `127.0.0.1` on purpose, so an iPhone can't reach it: for phone testing run the backend
  outside Docker on a trusted network (`python manage.py runserver 0.0.0.0:8000` with your
  machine's address in `DJANGO_ALLOWED_HOSTS`) and set `EXPO_PUBLIC_API_BASE_URL` to that
  address — or use the preview build against staging. Never point a development build at
  production.

## 5. Tests and checks

From `mobile/` (each also runs in CI, job `mobile`):

```bash
pnpm typecheck                    # tsc --noEmit, strict
pnpm lint                         # ESLint 9 + every react-native-a11y rule
pnpm exec jest src/features/home  # one feature's screen tests (RNTL + MSW, the real routes)
pnpm exec jest src/__tests__/a11y-owner.test.tsx src/__tests__/a11y-employee.test.tsx
pnpm test                         # everything: contract tests + the whole Jest suite (slow)
pnpm check-i18n                   # catalogue keys and ICU; fr-CA length warning
pnpm tokens:check && pnpm api:check
pnpm exec expo export --platform android --output-dir /tmp/numo9-export   # Metro + Hermes bundle
```

Jest needs no backend: screens run against MSW fixtures (`src/test/`). Run single files while you
work — the whole suite renders the full app hundreds of times.

## 6. Everyday tasks

| Task | Do |
|---|---|
| A new screen | Implement it in `src/features/<area>/`, re-export it from the route file in `app/`, add record routes to `RECORD_SCREENS` (`src/shell/RootNavigator.tsx`) |
| Call a new endpoint | Add it to `src/api/endpoints.manifest.json` in the same change (the Jest gate fails otherwise); new id kind → a row in `backend/tests/mobile_sweep_helpers.py` ([tenant sweep](tenant-sweep.md)) |
| The backend API changed | `cd backend && source .venv/bin/activate && cd ../mobile && pnpm api:gen` — commit `docs/api/openapi-internal-v1.json` and `src/api/schema.d.ts` |
| A new string | Add it to `frontend/messages/en-CA.json` and `fr-CA.json` under your `mobile<Area>` namespace (Canadian French — [French terminology sources](../i18n/sources.md)), list the namespace in `mobile/i18n.config.json`, run `pnpm i18n:export` |
| A design token changed | `pnpm tokens` regenerates `src/theme/tokens.ts` from `packages/ui/tokens/tokens.json` |
| Release, OTA update | [Versioning policy](versioning.md), [release runbook](release-runbook.md) |

## Where to read next

- [Architecture](architecture.md) — layers, providers, API client, cache and send queue, push,
  links, privacy, telemetry.
- ADRs [0023](../adr/0023-one-role-aware-mobile-app.md), [0024](../adr/0024-mobile-online-only-policy.md),
  [0025](../adr/0025-mobile-ota-update-policy.md).
- [Accessibility walkthrough](a11y-walkthrough.md) and [store-review checklist](store-checklist.md).
