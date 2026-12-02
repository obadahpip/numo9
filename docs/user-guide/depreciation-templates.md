# Depreciation templates

A **depreciation template** is your own method set for fixed assets: for each asset category, the
book method with its rate or useful life, the convention, the residual value, the CCA class and
the half-year rule. Once it is published for a tax year, every **new** asset of a matching
category starts from it — on the asset form, in the asset import, and when an asset is created
from a bill or a document. Open **Fixed assets → Depreciation templates**
(`/o/<org>/accounting/fixed-assets/templates`).

The file layout is described in the template schema (`docs/specs/depreciation-templates.md`).
Until your firm's own template files are confirmed, Numo9 ships a representative "client
furniture" template (furniture Class 8, declining balance 20 %…) built on that schema.

## Who can do what

- **Import, publish and apply** templates: the permission **Import, publish and apply depreciation
  templates** (`assets.templates`) — owners, admins and practice admins have it; accountants and
  accountant delegates don't.
- A **practice template** (it applies to every client the practice serves) also needs the
  practice permission **Change practice settings** — practice admins. Work in a client with the
  practice selected.
- Anyone who can see the asset register sees the templates and which version is active.

## Which template a new asset starts from

1. The **organisation's** published version for the asset's tax year, when it has a row for the
   asset's category;
2. otherwise the **practice's** published version (the practice serving the organisation);
3. otherwise the asset type's own defaults.

At each level the version for the greatest tax year that isn't after the asset's tax year
applies: a 2026 template keeps applying in 2027 until a 2027 version is published. The **tax
year** is the year in which the organisation's fiscal year containing the asset's in-service date
ends (with a 31 March year end, an asset put in service on 1 May 2026 is a 2027 asset). Whatever
you type on the asset yourself always wins.

## Importing a template

1. **Upload.** Choose the tax year, the level (this organisation or every client of your
   practice), the template file (CSV or Excel) and — for a CSV — the worked-example CSV. In an
   Excel file, put the worked example on a sheet named **Worked example**.
2. **Map columns.** Numo9 matches your headers to its fields (English and French headers);
   change any of them, or choose *Don't import*. Category, book method and CCA class are
   required.
3. **Review.** Every problem is listed with its sheet, **row and column** — a rate above 100 %,
   an unknown CCA class, a category listed twice, a straight-line row without a useful life… Use
   **Download errors as XLSX**, correct the file and upload it again.

The **worked example** is then recomputed with Numo9's own depreciation calculators — the same
ones the depreciation runs post with — and compared year by year **to the cent**:

- green **"Worked example reproduced to the cent"**: you can publish;
- red: a table shows each fiscal year's expected and computed amortization and the difference.
  Publishing is blocked until the template or the example is corrected.

**Save as draft version**, then **Publish for <year>**. Nothing is used before it is published.

## Versions

Each import is a new **version** for its tax year. A published version can't be edited — import a
new version instead. Publishing a second version for the same level and tax year **supersedes**
the first: it stays readable, marked *Superseded*.

The versions screen shows, for each tax year, the version active at the organisation and practice
level, and the **Active** badge on those versions. Tick two versions and choose **Compare the two
versions** to see, category by category, what is the same, changed, added or removed.

## Applying a template to existing assets

Publishing never changes existing assets. To bring them in line, choose **Apply to existing
assets…** on a published version:

1. the preview lists every asset (draft or registered) whose book method, rate, useful life or
   convention differs from the template, with the change — nothing is changed yet;
2. **Apply to N assets** runs in the background (follow it in the job tray); each asset changed is
   recorded in its audit history.

The change is prospective: depreciation already posted stays as it is, and the next runs use the
new settings. The CCA class of existing assets is not changed by this action.
