# Website analytics and the conversion funnel

Cookie-less, consent-free measurement of the public website (Q-01-T08 hook, Q-01-T26 funnel
events; analytics service and goals: Q-04-T09).

## Principles

- **No cookie, no `localStorage`, no identifier** on the visitor's device for analytics; events go
  by `navigator.sendBeacon` to a Plausible-compatible endpoint (`NUMO9_ANALYTICS_URL`, https only;
  site name `NUMO9_ANALYTICS_DOMAIN`). Nothing is sent without an endpoint, on the server, or when
  the visitor asks not to be tracked (Do Not Track / Global Privacy Control).
- **No personal values** in events: URLs are sent without query string or fragment, props hold
  names of things (CTA, funnel path, step, form type, package), never a person's data.
- The first-touch **source** of a visit (Q-02-T06) is kept in `sessionStorage` and sent only with a
  form or a sign-up — never to the analytics service.

## Funnel: page → CTA → sign-up step → completed

| Stage | Event | Props | Sent by |
|---|---|---|---|
| Page | `pageview` | — | `<WebAnalytics>` (website layout and `/subscribe`), every route change |
| CTA | `cta_click` | `cta`, `target` (path) | `<WebAnalytics>` — one click listener on the document: any `data-cta` element (`ButtonLink cta="…"`, pricing cards, demo button), or a link inside a CMS block (`data-block-type`) leading to a funnel entry (`/start/trial`, `/start/accountant`, `/demo`, `/subscribe`) → `cms_<block type>` |
| Sign-up step | `signup_step` | `path` (`accountant` / `organisation`), `step` | `SignupFunnel` on every step shown |
| Completed | `signup_completed` | `path` | `SignupFunnel` when the sign-up is accepted (verification email sent) |
| Demo | `demo_started`, `demo_created` | — | `DemoLauncher` |
| Lead | `lead_submitted` | `type` | Lead forms (Q-02-T07) |
| Subscribe | `checkout_started` | `package`, `interval` | `/subscribe` just before Stripe Checkout |

The catalogue is `frontend/src/web/funnelEvents.ts` (`FUNNEL_EVENTS`); tests in
`frontend/src/web/funnelEvents.test.tsx` and `analytics.test.ts`.

Naming a new CTA: give the link `data-cta="<page>_<place>_<action>"` (e.g. `home_hero_trial`) —
`ButtonLink` takes it as `cta`. CMS editors need nothing: CTA links of CMS blocks to a funnel entry
are counted automatically.

## Analytics service and goals (Q-04-T09)

**Self-hosted Plausible Community Edition** (`infra/analytics/docker-compose.plausible.yml`) on the
production host in `hel1` — visitor data never leaves Numo9's region and no third party sees it;
Plausible counts without cookies or persistent identifiers. Caddy serves it at
`https://stats.<domain>` (DNS plan `stats`, `noindex`). The website sends to
`NUMO9_ANALYTICS_URL=https://stats.<domain>/api/event` with `NUMO9_ANALYTICS_DOMAIN=www.<domain>`;
the middleware adds that origin to the CSP `connect-src`. The client may choose another
Plausible-compatible service by changing the two variables.

| Goal (custom event) | Sent by | When |
|---|---|---|
| `trial_started` | browser (`SignupFunnel`) | An organisation sign-up is accepted (verification email sent) |
| `accountant_signup` | browser (`SignupFunnel`) | An accountant sign-up is accepted |
| `demo_created` | browser (`DemoLauncher`) | The demo organisation opened |
| `subscription_started` | **server** (`numo9.platform.analytics.send_goal` from `billing.subscriptions.apply_status`) | Stripe confirms a subscription became active — a new one, a converted trial or a return; not a payment recovery (past due → active). Props: package, interval — no organisation, person or amount |

The server goal goes to `NUMO9_ANALYTICS_EVENTS_URL` (same endpoint, set on the backend) after the
billing transaction commits; a failure is logged and never affects billing.

Set-up: create the site `www.<domain>` in Plausible, then
`PLAUSIBLE_API_KEY=… python tools/ci/plausible_goals.py https://stats.<domain> infra/analytics/goals.json`
creates the four goals (idempotent); build the funnel *Website → trial* (page → CTA → sign-up
step → trial started) in Plausible's Funnels screen from these goals plus a `cta_click` and a
`signup_step` goal. Check on staging (manual acceptance): open `/en`, click "Start free trial",
complete a sign-up and a demo, run a test-mode subscription, then see the four goals in the
staging site's dashboard.

## Language dimension and funnels by language (X-03-T15)

Every event carries the custom property **`locale`** — `en-CA` or `fr-CA`:

| Source | Value | Code |
|---|---|---|
| Website pages and the app pages that send events (`/subscribe`) | the page's language, `<html lang>` (`fr…` → `fr-CA`, anything else → `en-CA`) | `frontend/src/web/analytics.ts` (`pageLocale`, added by `trackEvent` to every event) |
| Server goal `subscription_started` | the organisation's interface language (`Organisation.default_ui_locale`) | `numo9.platform.analytics.send_goal(locale=…)` from `billing.subscriptions` |

It is the only new value sent: a language, never a person or an organisation.

**Dashboard set-up** (once per Plausible site; `infra/analytics/goals.json`):

1. `PLAUSIBLE_API_KEY=… python tools/ci/plausible_goals.py https://stats.<domain> infra/analytics/goals.json`
   creates the goals, the funnel step goals (`cta_click`, `signup_step`) and the custom property
   `locale` (Sites API `custom-props`).
2. In Plausible → *Funnels*, create the three funnels of `goals.json` (`Website → trial`,
   `Website → accountant`, `Trial → subscription`); the Sites API has no funnel endpoint.
3. **EN vs FR sign-ups:** the dashboard's *Goal conversions* with the *Properties* breakdown
   `locale`; a funnel by language is the funnel with the filter `locale is fr-CA` (or `en-CA`).

Manual acceptance (staging): complete one sign-up from `/en/start/trial` and one from
`/fr/commencer/essai`, then see `trial_started` broken down as one `en-CA` and one `fr-CA`.

