# Website — content strategy & sitemap

Q-01-T01 · Deliverable Q-01 (site design & content), Phase 4
(`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`, §3 and card Q-01).

The public Numo9 website explains the products, shows live packages and prices with the founding
counter, and turns visitors into **accountant sign-ups**, **trial organisations** and **demo users**.
This page fixes who the site talks to, what it says, where each page sits and what each page asks
the visitor to do. Q-01-T03 (wireframes) and every page task build on it.

!!! note "Original wording — for client review"
    Every sentence below and every placeholder on the site is original Numo9 wording written by
    Gray Matter AI. No copy, structure or illustration is taken from another product's site
    (including Xero or any site used only as a quality reference). Final copy and the legal pages
    are client inputs (Phase 4 §1.5); until they arrive, placeholder text is marked
    **"For client review"** in the CMS (Q-03) and in the content checklist (Q-01-T25).

**Sign-off: pending — review with the project lead and the client** (Profitex).

## 1. Audiences

| Audience | Who they are | What they came for | What stops them | Primary conversion |
|---|---|---|---|---|
| **A — Accountants and bookkeepers** | Canadian practices (1–20 staff), CPAs, independent bookkeepers, already using another ledger for their clients | A place to run every client's books, filings and deadlines without paying per seat | "Another tool to pay for", migration effort, client resistance | Free accountant account (`/start/accountant`) |
| **B — Business owners** | Owners and finance leads of Canadian small and medium businesses (1–50 people); often sent by their accountant | Books, sales tax, payroll and stock that fit Canadian rules, at a clear price | Price surprises, "will it handle GST/HST and Quebec?", fear of being locked in | 30-day free trial (`/start/trial`) |
| **C — Evaluators** | Either of the above, not ready to sign up | See the product with real-looking data | Signing up before seeing anything | Instant demo (`/demo`) |
| **D — Returning customers** | Signed-in users who land on the public site | Get to their books | Hunting for "Sign in" | Sign in (header, always visible) |

Language: English (Canada) now; French (Canada) URLs exist from day one (`/fr/…`) and the French
copy ships in Phase 6 (X-03). Until then the French pages show the French message catalogue where
it exists and are reviewed by the client before launch.

## 2. Key messages (message map)

One **core promise**, five **pillars**. Each pillar has a proof point that the product really
delivers (with the deliverable that delivers it) — the site never claims something the app does not
do.

**Core promise:** *Canadian books, taxes and payroll in one place — free for your accountant, clear
for you.*

| # | Pillar | Headline (original wording) | Supporting line | Proof in the product | Audience |
|---|---|---|---|---|---|
| 1 | Free for accountants | **Accountants never pay.** | Open a free practice, add every client, and work from one workspace. Your clients choose their own package. | Practices are always free (decision 1, A-01, V-01…V-05, O-01…O-06) | A |
| 2 | Canadian tax built in | **GST/HST, QST and payroll the Canadian way.** | Filing cycles you can switch, returns you can trust, CRA and Revenu Québec terms throughout. | G-01…G-09, N-01…N-13, gap 31/39 | A, B |
| 3 | Revisions, not voids | **Fix an invoice without starting over.** | Edit a posted invoice and Numo9 keeps both versions: 101 becomes 101-1, with the history attached. | D-03b invoice revisions (decision 5) | A, B |
| 4 | Bank accounts that never lock | **Your bank account works from day one.** | Spend, receive and transfer before any reconciliation. Reconcile when it suits you — nothing waits for it. | F-01 never-locked banking (decision 6) | B |
| 5 | Two books | **One set of records, two views: accounting and tax.** | Statements for your lenders and statements for CRA, from the same entries, with every difference explained. | K two-book engine (decision 7) | A |

Secondary messages (used on product pages and the FAQ, never as hero lines):

- **Clear pricing** — prices shown before GST/HST, monthly or yearly, no hidden per-user fees
  beyond each package's user limit; read live from the catalogue (U-02).
- **Founding offer** — the first 1,000 paying organisations get every product; the counter on the
  site is the real number (U-08).
- **No lock-in** — export the full ledger at any time; an open API for Numo9's own apps (W-01).
- **Try before you sign up** — a demo organisation in seconds, no account needed (U-07); a 30-day
  trial with no card to start (U-05).

### Voice and tone

- Plain, confident, specific. Short sentences. Numbers instead of adjectives ("30-day trial", "first
  1,000"), never "best-in-class", "revolutionary", "seamless".
- Canadian English spelling and terms (see `design/glossary.md`): cheque, organisation, GST/HST,
  program account, remittance, vacation (never "annual leave"), province (never "state").
- Talk to one person: "you", "your accountant", "your clients".
- Say what happens next on every button ("Start free trial", "Open the demo", "Create my practice")
  — never "Submit" or "Learn more" on its own.
- No fear selling about CRA penalties; information, never tax advice.
- Testimonials and logos: **only genuine ones supplied by the client**; until then the social-proof
  area shows an honest placeholder in the CMS and is hidden on the public page.

## 3. Sitemap

Locale prefix on every page: `/en/…` (English, default `en-CA`) and `/fr/…` (French, `fr-CA`).
Slugs are the same in both languages so `hreflang` pairs are one-to-one (Q-04-T06); translated slugs
can be added in Phase 6 with redirects. On the website host, `/` redirects to `/en` or `/fr` from
the browser's language (Q-01-T20).

```
/en                              Home
├── /products                    Products overview (mega-nav also lists each product)
│   ├── /products/accounting
│   ├── /products/tax
│   ├── /products/payroll
│   ├── /products/inventory
│   └── /products/finance
├── /pricing                     Packages & Pricing (live), founding counter, recommender, FAQ
├── /accountants                 For Accountants (free account, workspace, portal, practice tools)
├── /demo                        Instant demo organisation
├── /start                       Choose: accountant (free) or business (trial)
│   ├── /start/accountant        Accountant sign-up funnel (3 steps)
│   └── /start/trial             Organisation trial funnel (3 steps)
├── /resources                   Resources / Blog list (CMS, Q-03)
│   └── /resources/<slug>        Article
├── /about                       About Numo9
├── /contact                     Contact (Q-02 form)
└── /legal
    ├── /legal/terms             Terms of Service
    ├── /legal/privacy           Privacy (PIPEDA)
    ├── /legal/acceptable-use    Acceptable Use
    ├── /legal/cookies           Cookies
    └── /legal/security          Security
```

Outside the locale tree: `/signup`, `/login` (app, A-02), `status.<domain>` (status page, footer
link, Q-04-T12), `/developers` (W-01).

### Page purposes and calls to action

Every page has **one primary call to action** and at most one secondary. "Sign in" is always in the
header; "Start free trial" is the header button on every page except the funnels themselves.

| Page | Purpose | Primary CTA | Secondary CTA | Content source |
|---|---|---|---|---|
| Home | State the promise, route each audience | Start free trial | Try the demo | Message catalogue now; CMS blocks later (Q-03) |
| Products overview | Five products at a glance, what's in every package for free | Compare packages | Try the demo | Catalogue API (names) + messages |
| Product page ×5 | Show what one product does, with proof points | Start free trial | Compare packages | CMS blocks (Q-01-T10) |
| Packages & Pricing | Live packages, prices, matrix, founding counter, recommender | Start free trial (per package) | Subscribe now (per package) | Catalogue API (live, 60 s) + snapshot fallback |
| For Accountants | Free account, workspace, client portal, practice tools | Create my free practice | Open the demo | Messages; CMS later |
| Demo | Open a demo organisation without an account | Open the demo | Start free trial | Messages + demo API (U-07) |
| Start | Choose a path | (two choices) | Sign in | Messages |
| Accountant funnel | Account → practice → verify email | Create my practice | — | Sign-up API (A-02) |
| Trial funnel | Account → organisation → package | Start my trial | — | Sign-up API (A-02/U-05), catalogue API |
| Resources | Articles for owners and accountants | Read article | Start free trial | CMS (Q-03) |
| About / Contact | Who builds Numo9; how to reach the team | Contact us (form) | — | CMS + Q-02 form |
| Legal ×5 | Terms, privacy, acceptable use, cookies, security | — | — | CMS (client-supplied text) |
| 404 / 500 | Never a dead end | Search / key links | Home | Messages |

### Funnels (targets from §3.4 F4 and the Q-01 card)

1. **Organisation trial** — Pricing or Home → `/start/trial` → (1) your account → (2) your
   organisation (name, province, BN optional) → (3) package → "check your email" → verified → the
   app's first screen. **Trial sign-up to first screen < 2 min.** One trial per BN and per email
   (U-05): duplicates get the plain-language message, with the way forward (choose a package).
2. **Accountant** — Home band or For Accountants → `/start/accountant` → (1) your account →
   (2) your practice (name, province) → (3) verify your email → the practice home (free, no card,
   never a trial).
3. **Subscribe now** — Pricing → package card "Subscribe now" → trial funnel with the package and
   billing interval chosen → after the first sign-in, Stripe Checkout (U-04) for that package.
4. **Demo** — any "Try the demo" → `/demo` → "Open the demo" → progress → the demo organisation
   (< 10 s, U-07).

## 4. Content rules for every page

- Prices come only from the live catalogue (U-02) or its dated snapshot; **never typed into copy**.
  Prices are shown **before GST/HST**, with the note on every price surface.
- The founding counter comes only from U-08 ("412 of 1,000 left"); when it reaches zero the badge
  reads "Founding offer complete" and the strategy hook (client's later marketing plan) takes the
  slot.
- Feature claims link to the matrix row or the product page that proves them.
- One H1 per page, written as a benefit; headings in sentence case.
- Every image has alt text (decorative ones `alt=""`); illustrations are original (Q-01-T02).
- No tracking cookies; analytics are cookie-less (Q-01-T08, Q-04-T09), so no cookie banner is
  needed for analytics.
- All copy lives in message keys (`web.*` in `frontend/messages/<locale>.json`) or in CMS locale
  fields (Q-03) — never hard-coded in components (Q-01-T24).

## 5. Approval checklist

- [ ] Audiences and conversions agreed with the client
- [ ] Core promise and the five pillars agreed (wording may change; the claims must stay provable)
- [ ] Sitemap and URL scheme agreed (same slugs in both languages until Phase 6)
- [ ] Client confirms which legal pages they will supply and by when
- [ ] Client confirms there are no testimonials yet (placeholder stays hidden) or supplies genuine ones
