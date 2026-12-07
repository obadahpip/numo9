# Website content-editing guide

This guide is for the people who keep the **public Numo9 website** up to date: which page shows
what, what you can change yourself in the website CMS, and what needs a developer. How to use the
CMS screens themselves (blocks, saving, publishing, history, images) is in
[Editing the Numo9 website](website-editor-guide.md).

## Where each page's words come from

| Website page | Address | Words come from | Who changes them |
|---|---|---|---|
| Home | `/en`, `/fr` | Message catalogue (`web.home.*`) + live founding counter | Developer |
| Products overview | `/en/products` | Message catalogue (`web.productPages.*`) | Developer |
| Accounting, Tax, Payroll, Inventory, Finance | `/en/products/<product>` | **CMS page `products-<product>`** | You |
| Packages & Pricing | `/en/pricing` | Message catalogue + live catalogue (prices, packages, matrix) | Developer / Platform owner (catalogue) |
| For accountants | `/en/accountants` | Message catalogue (`web.accountants.*`) | Developer |
| Demo, Start free trial, accountant sign-up | `/en/demo`, `/en/start/…` | Message catalogue | Developer |
| Resources (articles) | `/en/resources`, `/en/resources/<address>` | **CMS blog posts** | You |
| About | `/en/about` | **CMS page `about`** | You |
| Contact | `/en/contact` | **CMS page `contact`** (intro) + fixed contact routes and form | You (intro) |
| Terms, Privacy, Acceptable use, Cookies, Security | `/en/legal/<page>` | **CMS pages `legal-terms` … `legal-security`** | You, with the client's approved text |

Prices, packages, the feature matrix and the founding-offer counter are never typed into a page:
they come live from the product catalogue and update within a minute.

## Product pages

Each product page shows the blocks of its CMS page, top to bottom, in the order you set. A good
product page has:

1. **Hero** — the product as eyebrow, one promise as heading, one sentence under it, the
   *Start free trial* button (`/signup`) and *See packages* (`/pricing`).
2. **Product highlight** — what the product does, three to six bullets.
3. **Feature grid** — three points with icons.
4. **FAQ** — two to four questions people ask before buying.
5. **Call to action** — the closing band.

The first hero becomes the page's main heading (h1). The website adds the "Works with the rest of
Numo9" tiles under your blocks — you don't need to link the other products yourself.

If a product page isn't published (or the CMS can't be reached), the website still shows a short
page for that product from the message catalogue, so the menu never leads to an error.

## Links in blocks

Write links **without a language**: `/pricing`, `/demo`, `/products/tax`, `/contact`. The website
puts them in the visitor's language (`/fr/pricing` on a French page). Two special cases:

- `/signup` (also `/trial`, `/free-trial`) opens the **free-trial sign-up** of the website.
- App addresses (`/login`) and full `https://` addresses are left as written.

## French pages

Each page has an English and a French version, published separately. Until the French version of
a page is published, the French website shows the short catalogue version of that page (in
French) — never English text on a French page. French copy is planned for Phase 6.

## Articles (Resources)

- **Website CMS → Blog posts → Add**: title, address (lower-case words with hyphens — it becomes
  `/en/resources/<address>`), summary (shown on the list and to search engines), the article, the
  author, a topic.
- Set the status to **Published** (or **Scheduled** with a time). The list shows the newest first,
  12 per page.
- Keep the English and French versions of one article under the same *translation key*.

When no article is published, the Resources page says the first guides are on the way and offers
the demo.

## Legal pages

Legal text is supplied and approved by the client. Until a legal page is published, the website
shows "This page is being finalised" with a link to Contact, and search engines are asked not to
index it.

To publish the client's text:

1. Open the page (`legal-privacy`, …), replace the draft in its rich-text block with the approved
   text. Start sections with `<h2>`; the page title is already the main heading.
2. Save with a note ("Approved text from <name>, <date>"), check it with **Preview**, then
   **Publish latest version now**.
3. The page shows "Last updated" with the publication date. Publish a new version for every
   change, so the date stays true.

## Contact page

The CMS page `contact` is the short intro under the "Contact us" heading. Below it the website
shows three routes (demo, accountants, existing customers) and the contact form (lead capture,
Q-02), with the address set in `NUMO9_CONTACT_EMAIL` under it as another way to write, if there is
one. The Demo page also has "Book a guided demo", For Accountants the partnership enquiry and
Resources the newsletter sign-up — all four forms are described in
[Lead capture](../architecture/leads.md).

## Images

Upload images in the media library (alt text required). The website gets smaller copies made
automatically — AVIF for browsers that support it, WebP for the others — and reserves each
image's space so the page doesn't jump while it loads. Use photos at least 1,600 px wide for
full-width images.

## Placeholder copy and the review checklist

The initial page set (`manage.py cms_import`) contains original placeholder copy written by the
Numo9 team. Every placeholder is marked for client review: its version note reads "Initial page
set: placeholder copy for client review", and the About, Contact, legal drafts and articles also
say so in the text. The [content review checklist](../design/website/content-checklist.md) lists
every page, its status and what the client must supply. When the client's copy replaces a
placeholder, remove the marker and tick the page in the checklist.

## Checklist before publishing

- Plain Canadian English (and Canadian French): GST/HST, cheque, payroll, vacation.
- One main button per hero; button labels of 40 characters at most.
- Every image has alt text (the media library requires it).
- No prices typed into text.
- Preview on a phone width as well as a computer.

## For administrators

- `NUMO9_PUBLIC_API_URL` (else `NUMO9_BACKEND_URL`) — where the website reads the catalogue and
  the CMS on the server. If the CMS doesn't answer within 3 seconds, pages show their fallback copy.
- `NUMO9_CONTACT_EMAIL` — the public address shown under the contact form on Contact.
- `NUMO9_CAPTCHA_PROVIDER` (`turnstile` or `hcaptcha`) and `NUMO9_CAPTCHA_SITE_KEY` — the lead
  forms' CAPTCHA widget (Q-02); the API needs the matching secret (`NUMO9_CAPTCHA_SECRET`).
- `NUMO9_CMS_REVALIDATE_SECRET` — shared with the backend so a publication shows within seconds
  (otherwise within a minute).
- Page ↔ CMS slug mapping: `frontend/src/web/content/pages.ts`; link rewriting:
  `frontend/src/web/content/links.ts`.
