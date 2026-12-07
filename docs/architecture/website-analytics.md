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
