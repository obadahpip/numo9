# Website CMS (Q-03)

The public Numo9 website (Q-01) reads its words from a headless CMS kept in the Django admin, so the
Platform Owner and Content Editors change pages, blog posts, FAQs and legal pages **without a
deploy**. The CMS is platform data: it belongs to no organisation (`numo9.website_cms`, every model
on the tenancy allow-list).

## Content model (Q-03-T01)

```
Page ─┬─ PageLocale (en-ca) ─┬─ PageRevision v1, v2, v3 … (append-only)
      │                      ├─ latest_revision      → what the editor and the preview see
      │                      └─ published_revision   → what the public API serves
      └─ PageLocale (fr-ca) ─ …
BlogPost (one row per locale, linked by translation_key)
FAQItem  (one row per locale, grouped by topic, linked by translation_key)
MediaAsset (one image, alt text per locale, renditions)
```

| Model | Holds | Key rules |
|---|---|---|
| `Page` | The page as a site object: internal `key` (`home`, `pricing`, `legal-privacy`), `kind` (standard, product, legal, landing) | `key` unique; a page exists once whatever its locales |
| `PageLocale` | One language of a page: `locale` (`en-ca` / `fr-ca`), `slug`, `status`, `publish_at`, `latest_revision`, `published_revision`, `published_at` | slug unique **per locale**; one row per page × locale |
| `PageRevision` | A saved version: `number` (1, 2, 3 … per locale), `title`, `meta_title`, `meta_description`, `blocks` (JSON list), `note`, `restored_from`, author, time | **append-only** — never updated or deleted (database trigger); a rollback is a new revision |
| `BlogPost` | An article: locale, slug, title, excerpt, body (sanitised rich text), cover image, author name, status, `publish_at`, `published_at`, topic tags | slug unique per locale |
| `FAQItem` | One question and its answer (sanitised rich text), locale, topic, order, status | read by the FAQ block (`source: topic`) and the FAQ endpoint |
| `MediaAsset` | An uploaded image in object storage (A-06): key, name, type, size, SHA-256, width × height, `alt_text_en` (required), `alt_text_fr`, renditions | an image without alt text is refused |

### Status of a page locale

| Status | Meaning | Public API |
|---|---|---|
| `draft` | Never published (or taken down and edited again) | 404 |
| `scheduled` | `publish_at` set; the scheduler publishes the latest revision at that minute | 404 until then (or the previous published revision, if there is one) |
| `published` | `published_revision` is live; later saves are kept as unpublished changes until the next publish | the published revision |
| `archived` | Taken off the site; history kept | 404 |

Saving never changes what the public sees: only **Publish** (now or scheduled) moves
`published_revision`.

### Block catalogue

A page's `blocks` is an ordered list of typed blocks, never free layout HTML:

```json
{"id": "hero-1", "type": "hero", "data": {"heading": "…", "primary_cta": {"label": "…", "href": "/signup"}}}
```

The schemas are JSON Schema 2020-12 files in `backend/numo9/website_cms/schemas/` — one per type
plus `common.schema.json` (link, href, media, rich text, tone, product, icon). The same files are the
contract of the website's block renderer (Q-03-T13).

| Type | Purpose | Required fields | Optional fields |
|---|---|---|---|
| `hero` | Top-of-page band | `heading`, `primary_cta` | `eyebrow`, `subheading`, `secondary_cta`, `image`, `tone` |
| `feature_grid` | 2–4 columns of short features | `items` (1–12: `title`, `body`) | `heading`, `intro`, `columns`, item `icon` / `link` |
| `product_highlight` | One Numo9 product | `product`, `heading` | `body`, `bullets` (≤ 6), `link`, `image`, `image_side` |
| `comparison` | Capabilities across 2–4 columns | `columns`, `rows` (`label`, `values` yes/no/short text) | `heading`, `note`, column `highlight` |
| `pricing_embed` | Live packages and prices (U-02) | — | `heading`, `intro`, `default_interval`, `show_toggle`, `show_matrix`, `highlight_package` |
| `faq` | Questions and answers | `source` (`inline` → `items`, `topic` → `topic`) | `heading` |
| `cta` | Closing call to action | `heading`, `primary_cta` | `body`, `secondary_cta`, `tone` |
| `rich_text` | Formatted text (legal pages, articles) | `html` | — |
| `image` | One image from the media library | `media` | `caption`, `width` |

Rules built into the schemas:

- every object refuses unknown fields (`additionalProperties: false`) — an editor can't slip
  markup or settings in through a field the website doesn't know;
- links (`href`) are a site path, an `https://` address, `mailto:` or an `#anchor` — never
  `javascript:`, `data:` or plain `http://`;
- prices are never typed into the CMS: `pricing_embed` only says *where* the live prices go;
- images are referenced by the media asset's public id, so the alt text always comes from the media
  library (in the page's language);
- rich-text fields (`common#/$defs/rich_text`) are sanitised on save with an allow-list (no script,
  style, event handlers or inline styles);
- a page has at most 40 blocks; block `id`s are unique within the page.

### Tone and brand

`tone` is `light` (white surface), `dark` (black surface) or `brand` (yellow surface with black
text). Yellow is never used as text colour on white (Phase 4 §3.1 rule 11).

## Validation and sanitising (Q-03-T03)

Every page content passes `numo9.website_cms.validation.clean_blocks(blocks)` before it is
stored — from the editor, a rollback or `cms_import`. It returns the blocks ready to save or raises
`ContentInvalid` listing **every** problem, never a half-valid page:

```json
{"block": 2, "block_id": "hero-1", "type": "hero", "field": "primary_cta.href",
 "code": "cms.block.bad_link",
 "message": "Use a site path (/pricing), an https:// address, a mailto: address or an #anchor."}
```

Checks: a list of at most 40 blocks; known block types; the block's JSON Schema (required and
unknown fields, lengths, link schemes, choices, list sizes — each schema error turned into a
plain-language, translated message with a one-based field path such as `items.2.title`); unique
block ids; one value per column in a comparison row; every referenced image exists in the media
library and is not archived.

Rich text (`rich_text.html`, FAQ answers, blog bodies, `FAQItem.answer`) is sanitised **on save**
by `sanitise_html` (nh3 / ammonia, allow-list): kept — h2–h4 (with `id` for anchors), p, br,
strong / em / b / i / u / s, sup / sub, ul / ol / li, a (`href`, `title`, `hreflang`), blockquote,
code / pre, hr, simple tables; removed — `script`, `style`, `iframe`, `object`, `embed`, `svg`,
`math`, `template`, `noscript` with their content, every event handler, `style` / `class`, images
(use an `image` block), `target`, and links that aren't `https:`, `mailto:` or relative. Every
link gets `rel="noopener noreferrer"`. The website still sends a strict Content Security Policy
(S-03-T02), so even a sanitiser bug can't run a script.

## Editing workflow and the admin editor (Q-03-T04)

`numo9.website_cms.services` is the only way content changes:

| Function | Effect |
|---|---|
| `save_revision(page, locale, slug=, title=, blocks=, …)` | validates (`clean_blocks`), checks the slug is free in that language, writes revision *n + 1* under a row lock, points `latest_revision` at it (creates the page language on first save; an archived page becomes a draft again). **Every save is a revision**; the public never sees a save. |
| `publish(page_locale)` | `published_revision = latest_revision`, status `published`, `published_at = now` |
| `schedule(page_locale, at)` / `unschedule` | status `scheduled` with `publish_at` in the future / back to `published` or `draft` |
| `unpublish(page_locale)` | status `archived`, nothing served; history kept |

`services.ON_PUBLISH` hooks run after commit when what the public sees changes (revalidation
webhook, Q-03-T09).

The Django admin (`/admin/website_cms/`) is the editor:

- **Website pages** — list with each language's status ("Published · unpublished changes"); adding
  a page (key + kind) opens its English editor; the page screen lists both languages with their
  address.
- **Language editor** (`/admin/website_cms/page/<id>/locale/<en-ca|fr-ca>/`) — language tabs; status
  panel (on the site, latest version, schedule; *Publish latest version now*, *Schedule* (Toronto
  time), *Cancel schedule*, *Take off the site*); page fields (address, title, search title and
  description, "what changed"); one typed form per block, generated from the block schema
  (`editor.py`: text inputs, text areas, link label + address, media picker, selects, checkboxes,
  "one per line" lists and "one item per line, cells separated by |" item lists); *Add block*,
  ↑ / ↓ and *Remove this block* re-render the screen without saving; *Save* / *Save and publish*.
  Problems from the validation service are listed on the block and field they concern and nothing
  is stored.
- **Blog posts** and **FAQ items** — standard admin forms; rich text sanitised on save; a scheduled
  post needs its time.

## Revisions: history, comparison, rollback (Q-03-T05)

`numo9.website_cms.revisions`:

- `history(page_locale)` — every revision newest first (who, when, note, restored from);
- `compare(older, newer)` — page fields changed, blocks **added / removed / changed / moved by
  block id** (a moved block is not reported as removed and added), and a line diff of a readable
  text form (page fields, then each block's data as sorted JSON);
- `rollback(page_locale, number)` — writes a **new** revision with the chosen revision's content,
  `restored_from` set and the note "Restored from version *n*". The content is validated again (an
  image archived since is reported) and the published version doesn't change until *Publish*.

Admin screens: *History and earlier versions* (from the editor) lists the versions with "on the
site" / "latest" markers, *Compare with previous* and *Restore version n* (POST only); the
comparison screen shows the summary and the coloured line diff.

## Scheduled publishing (Q-03-T06)

Celery beat runs `numo9.website_cms.publish_scheduled` (platform job, queue `default`) **every
minute**; the A-08 locked scheduler starts each tick once (`start_job(key="beat:<name>:<tick>")`).
`scheduler.publish_due(now)` claims due rows with `SELECT … FOR UPDATE SKIP LOCKED` and publishes:

- page languages `scheduled` with `publish_at <= now` — their **latest** revision at that moment
  (an edit saved after scheduling goes live too), event `scheduled_published` for the revalidation
  webhook;
- blog posts `scheduled` with `publish_at <= now` — status `published`, `published_at` = the
  scheduled time.

`services.schedule` keeps times to the minute (seconds dropped), so a page scheduled for 10:05
(Toronto) goes live with the 10:05 tick and never before; a second tick finds nothing to publish.

## Public content API (Q-03-T07)

Mounted at `/api/public/v1/` (the public website API root of Phase 4), anyone, no session,
**published content only**:

| Endpoint | Answer |
|---|---|
| `GET cms/pages/<locale>/` | Published pages of a language: key, kind, slug, title, published_at, alternates (routes, sitemap) |
| `GET cms/pages/<locale>/<slug>/` | One page: title, `meta_title` (search title or title), `meta_description`, `blocks` of the **published revision**, `version`, `published_at`, `alternates` (the other language's address when published), `media` (alt text in the page's language, width, height, type — by public id), `faq_topics` (published FAQ items of each topic an FAQ block reads) |
| `GET cms/blog/<locale>/?page=&topic=` | Published articles newest first, 12 per page: `count`, `page`, `pages`, `results` |
| `GET cms/blog/<locale>/<slug>/` | One published article: body (sanitised HTML), cover, alternates |
| `GET cms/faq/<locale>/?topic=` | Published FAQ items in order |

`<locale>` is `en-ca` / `fr-ca` (case-insensitive). A page that was never published, is scheduled
but not live yet, is archived, or doesn't exist answers the same **404** `cms.page.not_found`
(articles: `cms.blog.not_found`) — the API never reveals unpublished content, and a save made
after publishing is never served until it is published.

Caching (`cache.py`): every answer is cached on the server for 60 s under a key that includes the
CMS *generation*, bumped after commit by any save of a page language, blog post, FAQ item or media
asset (and so by publish / schedule / unpublish): a publication is never hidden by the server
cache. Responses say `Cache-Control: public, max-age=60`.

## Preview (Q-03-T08)

The editor's *Preview the latest version on the website* link (valid one hour) opens
`<NUMO9_WEBSITE_URL>/api/cms/preview?token=…`. The token is signed by Django
(`django.core.signing`, salt `numo9.cms.preview`) and names one page language.

1. The Next.js route `frontend/src/app/api/cms/preview/route.ts` checks it with
   `GET /api/public/v1/cms/preview/?token=` — the page built from its **latest** revision with
   `preview: true`, `Cache-Control: no-store`, `X-Robots-Tag: noindex, nofollow`; a forged or
   expired token answers 404 `cms.preview.expired` and nothing changes.
2. A valid token turns on Next.js **draft mode** and is kept in the http-only cookie
   `numo9_cms_preview` (one hour), then the browser opens `/cms/<locale>/<slug>`.
3. `website/cms/load.ts` reads the preview endpoint only in draft mode **and** with the cookie
   **and** for the same page; everyone else gets published content (ISR). The page shows a banner
   "Preview: version n, not published yet" with *Leave preview* (`/api/cms/preview/exit`, which
   only returns to site paths).

Setting: `NUMO9_WEBSITE_URL` (default `NUMO9_FRONTEND_URL`); the website needs
`NUMO9_BACKEND_URL` to reach the API server-side.

The generic route `/cms/<locale>/<slug>` and the module `frontend/src/website/cms/` (types,
`api.ts` readers with cache tags, `load.ts`, `CmsPageView`) are the integration points for the
public website pages (Q-01).

## On-publish revalidation webhook (Q-03-T09)

The website fetches CMS content with ISR (`revalidate: 60`) and cache tags; publishing tells it
which tags to drop, so a change shows on the next visit instead of after a minute:

| Change | Tags |
|---|---|
| Page language published / scheduled publication / taken off the site | `cms:page:<locale>:<slug>`, `cms:pages:<locale>` |
| Blog post published (admin or scheduler) or withdrawn | `cms:post:<locale>:<slug>`, `cms:blog:<locale>` |
| FAQ item saved | `cms:faq:<locale>`, `cms` (FAQ items appear inside pages) |

1. `numo9.website_cms.revalidation` hooks (`services.ON_PUBLISH`, `ON_BLOG_CHANGE`, FAQ
   `post_save`) queue the Celery task `numo9.website_cms.revalidate` (queue `io`) after commit.
2. The task POSTs `{"tags": […], "event": "page.published", "sent_at": …}` to
   `NUMO9_CMS_REVALIDATE_URL` (default `<NUMO9_WEBSITE_URL>/api/cms/revalidate`) with
   `Numo9-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256(secret, "<t>.<body>")>`; timeout 5 s;
   retries 2, 4, 8, 16, 30, 30 s.
3. The Next.js route `frontend/src/app/api/cms/revalidate/route.ts` checks the signature
   (constant-time, ±5 minutes), accepts only `cms…` tags (≤ 50) and calls `revalidateTag` for each;
   401 for a bad signature, 400 for a bad body.

Secret: `NUMO9_CMS_REVALIDATE_SECRET`, the same value in the backend and the website environment
(empty in the backend = nothing sent, for development). If every attempt fails, ISR's 60-second
revalidation still brings the change within a minute.

## Media library (Q-03-T10)

`numo9.website_cms.media.upload(data, filename, alt_text_en=, alt_text_fr=)` — used by the admin's
*Media library → Add*:

- **English alt text is required** (`cms.media.alt_required`): checked first, nothing is stored
  without it (the database refuses a blank one too); French alt text falls back to English;
- PNG, JPEG, WebP or GIF, ≤ 10 MB, ≤ 40 megapixels, recognised from the content by Pillow; SVG and
  anything else refused (`cms.media.not_an_image`);
- the original goes to the A-06 `files` bucket under `cms/<yyyy>/<mm>/<random>/<safe name>`, with
  WebP **renditions** 480 / 960 / 1600 px wide (only those narrower than the original) in the same
  folder (`renditions` records key, height, size).

The public content API adds `url` (`/api/public/v1/cms/media/<id>/`) and `renditions`
(`[{width, url: …?w=<width>}]`) to each media entry. That endpoint redirects (302,
`Cache-Control: public, max-age=240`) to a 5-minute signed address of the original or of the
smallest rendition at least `w` wide; an archived image answers 404 `cms.media.gone`. Images are
archived (admin action), never deleted; archived images leave the editor's picker and a page or
rollback using one is refused by the validation service.

## Who may edit, and the audit trail (Q-03-T11)

- Permission `platform.cms.edit` (platform scope, high risk): held by the system role **Content
  editor** (`content_editor`) and by the Platform owner (every platform permission). Platform
  support does **not** have it.
- `access.can_edit(user)` = active + `is_staff` (the Django admin) + `platform.cms.edit`. Every CMS
  admin screen (pages, language editor, history, comparison, rollback, blog, FAQ, media) asks it:
  anyone else gets **403** and doesn't see the "Website CMS" section.
- To make someone a content editor: give them `is_staff` and assign the platform role *Content
  editor* (`RoleAssignment` with no organisation or practice).
- Audit (A-04, platform events, no organisation; `?scope=cms`): `cms.page.created` / `changed`,
  `cms.page.saved` (language, version, note, restored version), `cms.page.published` (version,
  `scheduled`), `cms.page.scheduled`, `cms.page.unscheduled`, `cms.page.unpublished`,
  `cms.media.uploaded`, `cms.media.updated` (alt text before / after), `cms.media.archived`,
  `cms.blog.saved`, `cms.blog.published` (scheduler), `cms.faq.saved` — with the editor as actor
  (the scheduler's publications as the system).

## Import and export (Q-03-T12)

`manage.py cms_export [--output file.json]` and `manage.py cms_import [file.json] [--note …]`
(`numo9.website_cms.transfer`). Format `numo9-cms` version 1 — editor content only, no database
ids or timestamps (blog dates excepted), sorted, so the same content exports byte-for-byte the
same and files move between environments:

- `pages[]` — `key`, `kind`, `locales[]` with `locale`, `slug`, `title`, `meta_title`,
  `meta_description`, `blocks` (the **latest** revision) and `published` (that revision is live);
- `faq[]` and `blog[]` — matched on import by `translation_key` + `locale`;
- `media[]` — the images the content uses (id, file name, alt texts), for reference: images aren't
  carried, and a block naming an image missing from the target library is refused.

Import runs through the editing services in one transaction (validated and sanitised; a revision
only when the content differs from the latest; published when the file says so; any invalid page →
nothing imported). Importing the same file twice changes nothing.

Without a file, `cms_import` loads the **initial page set** shipped in
`backend/numo9/website_cms/seed/initial_pages.json` (14 English pages: home, pricing, for
accountants, the five product pages, about — published — and the five legal pages — drafts — plus
4 pricing FAQ items). The copy is original Numo9 placeholder wording **for client review**
(revision note "Initial page set: placeholder copy for client review"); legal pages stay drafts
until Profitex supplies their text; French versions come with Phase 6.

## Block renderer (Q-03-T13)

- **Components** — `packages/ui/src/web-blocks/WebBlocks.tsx` (exported from `@numo9/ui`):
  `HeroBlock`, `FeatureGridBlock`, `ProductHighlightBlock`, `ComparisonBlock`, `PricingEmbedBlock`,
  `FaqBlock`, `CtaBlock`, `RichTextBlock`, `ImageBlock`. Plain props (translated text, resolved
  images), original Numo9 design on the design tokens: tones light / dark / brand (yellow surface
  with black text, never yellow text on white), 44 px action targets, comparison cells that speak
  "Included" / "Not included", FAQ as native `<details>`, images with `srcSet`, width / height and
  lazy loading. Rich text and FAQ answers are inserted as HTML only because the CMS sanitises them
  on save. Stories: `Website/Blocks` in Storybook, one per block type.
- **Renderer** — `frontend/src/website/cms/BlockRenderer.tsx`: `RENDERERS` maps every block type to
  its component (typed by `types.ts`); images from the page's `media` map (alt text in the page's
  language, renditions as `srcSet`), FAQ topic blocks from `faq_topics`, product names and table
  words from the message catalogue, the first hero as the page's `h1`. The pricing embed renders
  `renderPricing(data)` — **integration point for the live pricing table of Q-01** — and a link to
  `/pricing` until it is given. A block of an unknown type is skipped.
- **Contract tests** — the stories test and the renderer test read the backend schema folder: a
  new block type without a story, a TypeScript type or a renderer fails the frontend tests.
