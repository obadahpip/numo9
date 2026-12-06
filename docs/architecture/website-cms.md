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
