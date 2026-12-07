# Editing the Numo9 website (content editor guide)

The words, images, blog posts and FAQs of the public Numo9 website live in the **website CMS**.
You change them in your browser — no developer and no deploy needed. Changes go live when you
publish them, usually within seconds.

Which website page shows which CMS page, how links and French pages behave, articles, legal pages
and the review checklist: see the [website content-editing guide](website-content-guide.md).

## Before you start

- You need a Numo9 staff account with the **Content editor** role (or Platform owner). Ask the
  Platform owner to give it to you.
- Sign in at `https://<api-domain>/admin/` and open **Website CMS**. Without the role you get
  "403 Forbidden" and don't see the section.

## How a page is organised

- A **page** (for example *pricing*) has one version per **language**: English (Canada) and French
  (Canada). Each language has its own address, title and content.
- The content is a list of **blocks**, from top to bottom:

| Block | Use it for |
|---|---|
| Hero | The band at the top: one heading, one main button, an optional second button and image |
| Feature grid | Two to four columns of short points, each with an optional icon and link |
| Product highlight | One Numo9 product: a few lines, up to six bullets, a link |
| Comparison table | Yes / no or short text across two to four columns |
| Pricing embed | Where the live packages and prices appear — you never type prices |
| FAQ | Questions written in the block, or every published question of a topic |
| Call to action | A closing band with a heading and one or two buttons |
| Rich text | Formatted text: legal pages, longer explanations |
| Image | One image from the media library, with a caption |

- **Saving never changes the website.** Every save keeps a new *version*; visitors see the
  published version until you publish another one.

## Edit a page

1. **Website CMS → Website pages**, click the page, then the language (English / Français).
2. Change the **Page** fields if needed:
    - *Address* — lower-case words joined by hyphens (`pricing`, `products-payroll`). Changing it
      changes the page's web address.
    - *Title* — the page name; *Search title* (70 characters at most) and *Search description* are
      what search engines show.
    - *What changed* — a short note for the history ("New spring offer").
3. Change the **blocks**:
    - Type in the fields of each block. Fields marked *(optional)* can stay empty.
    - **Links** have a label and an address: a site path (`/pricing`), an `https://` address, a
      `mailto:` address or an `#anchor`.
    - **Lists of items** (feature grid items, comparison rows, inline FAQ) are one item per line,
      cells separated by `|` in the order shown under the field. Example for a comparison row:
      `Invoice revisions with history | yes | no`.
    - **Rich text** accepts simple HTML: `<h2>`–`<h4>`, `<p>`, `<strong>`, `<em>`, lists, links,
      quotes, simple tables. Anything else (scripts, styles, images) is removed when you save.
    - **Add block** adds a block at the end; ↑ and ↓ move a block; tick *Remove this block* to drop
      it. These don't save — the screen says "Changes on this screen aren't saved yet".
4. Click **Save**. If something is wrong, nothing is saved and each problem is shown on its block
   ("primary_cta.href: Use a site path…"). Fix and save again.
5. Click **Preview the latest version on the website** to see the page as visitors will, with a
   "Preview" banner. The link works for one hour.

## Publish, schedule, take down

From the **Status** panel of the language:

- **Publish latest version now** — the website shows it within seconds (and in any case within a
  minute).
- **Save and publish** (at the bottom of the editor) saves and publishes in one step.
- **Schedule** — pick a date and time (Toronto time); the latest version goes live at that minute.
  The current version stays on the site until then. **Cancel schedule** stops it.
- **Take off the site** — visitors get "page not found"; the history is kept and you can publish
  again later.

Publish each language separately: publishing English doesn't publish French.

## History and restoring an earlier version

**History and earlier versions** lists every version with who saved it and the note. **Compare
with previous** shows what changed (blocks added, removed, changed or moved, and the text line by
line). **Restore version n** saves that version again as the newest one; publish it to put it on the
site.

## Images (media library)

1. **Website CMS → Media library → Add**.
2. Choose a PNG, JPEG, WebP or GIF image (10 MB at most; SVG isn't accepted).
3. Write the **English alt text** — what the image shows, for people using a screen reader. It's
   required. Add the French alt text when you have it.
4. Save. Smaller copies are made automatically so the website loads fast on phones.

Pick the image in a hero, product highlight or image block. Images are never deleted: **Archive
selected images** removes them from the picker and the website. A page that still uses an
archived image can't be saved until you choose another image.

## Blog posts and FAQ

- **Blog posts** — one post per language (link the English and French versions with the same
  *translation key*). Set the status to *Published*, or *Scheduled* with a *Publish at* time.
- **FAQ items** — a question, its answer (simple HTML), a *topic* (`pricing`, `payroll`…) and an
  order. An FAQ block set to *topic* shows every published question of that topic.

## Good practice

- Write in plain Canadian English (and Canadian French): GST/HST, cheque, payroll, vacation.
- Prices and the founding-offer counter come from the product catalogue — never type them in a
  page.
- Placeholder copy from the initial page set is marked "for client review"; legal pages stay
  unpublished until their final text is in.
- Every change is recorded in the audit log with your name.

## For administrators

- Importing or exporting all content between environments: `manage.py cms_export` /
  `manage.py cms_import` (see [Website CMS](../architecture/website-cms.md#import-and-export-q-03-t12)).
- Settings: `NUMO9_WEBSITE_URL` (where previews open), `NUMO9_CMS_REVALIDATE_SECRET` (shared with
  the website, for instant publishing).
