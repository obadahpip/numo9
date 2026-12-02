# ADR-0012: Document extraction — a provider interface, an on-server default engine (pdfplumber + Tesseract) and data-residency rules for optional paid readers

| | |
|---|---|
| **Status** | proposed — becomes accepted when the E-05 pull request is merged |
| **Date** | 2026-12-02 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR); the Client decides whether a paid reader is ever turned on (fees are the Client's) |
| **Deliverable / task** | E-05-T02. Implemented by E-05-T03 … T20; the register entry is SP-09 of the [data-residency register](../security/data-residency-register.md). |

## Context and problem statement

E-05 (phase plan §6.9, gaps #32 and #51) reads receipts and bills that arrive in the A-06 documents
inbox — by the organisation's inbound email address, by upload, later by the mobile app — and
proposes supplier, date, invoice number, amounts, tax and lines **with a confidence per field**.
Nothing is created until a person confirms. Two questions need a decision before any code: **how
the reading engine is plugged in** (the plan asks for a pluggable provider with an optional paid
one, chosen by the Client) and **where a document may be sent to be read** — documents are
personal and financial data (data class D-08), stored in Finland under
[ADR-0002](0002-hetzner-helsinki-hosting.md), and the register forbids any undeclared destination.

## Decision drivers

1. **Privacy by default** — a document never leaves Numo9's own servers unless the Client turned a
   paid reader on for that organisation, and only to a region the register allows (ADR-0002 rule
   2; register rule 1).
2. **Included in Accounting** (gap #51) — the default reader has no per-page fee, so capture can be
   part of the Accounting product, not a paid add-on.
3. **Honest confidence** (gap #32) — every field carries a score in [0, 1] that the review screen
   shows; the score must mean the same whatever engine produced the text.
4. **Swappable without UI change** — changing the reader changes no screen, no API and no stored
   shape (E-05-T20 acceptance).
5. **Testable offline** — CI runs the whole flow with no network and no paid account; Tesseract
   tests skip cleanly where the binary is missing but run in the project container and CI.
6. **French and English** receipts, photos that are rotated or skewed, multi-page PDFs.

## Considered options

1. **Provider interface + on-server default (pdfplumber text layer, else Tesseract 5 OCR en+fr
   with deskew / rotation) + Numo9's own field parsers and confidence scoring; paid readers are
   adapters behind a per-organisation feature flag and a region allow-list** — chosen.
2. A paid cloud reader as the only engine (Azure AI Document Intelligence, Google Document AI,
   Mindee, AWS Textract) — rejected as the default: every document would leave the EU servers
   (driver 1), a per-page fee would make capture a paid add-on (driver 2), and CI would need a
   network account (driver 5).
3. An on-server ML model (layout transformer, Donut / LayoutLM-style) — rejected for now: a GPU or a
   multi-GB CPU model on the single CPX32 server (ADR-0002), and no labelled Canadian receipt set to
   fine-tune on. The interface leaves room for it later.
4. Tesseract only, also on PDFs with a text layer — rejected: most emailed bills are generated
   PDFs whose text layer is exact; OCR'ing them loses accuracy and time.

## Decision outcome

**Chosen option:** option 1.

### The interface

```python
class ExtractionProvider(Protocol):
    key: str             # "onserver", "fixture", "azure_di"…
    region: str          # where the document is processed: "onserver" or a region code ("eu", "ca"…)
    def extract(self, data: bytes, mime: str, *, name: str = "") -> ExtractionResult: ...
```

`ExtractionResult` is provider-neutral: the pages (size in points), the **words** with their page
and bounding box (normalised 0–1, top-left origin), the source (`text_layer`, `ocr`, `provider`)
and its quality (mean OCR word confidence, or 1.0 for a text layer), optional **fields already
named by the provider** with the provider's own confidence, and the rotation / skew applied. The
same parsers (E-05-T06), confidence scoring (T07), supplier matching (T08), tax mapping (T09),
duplicate check (T10) and period tagging (T13) run on every provider's result, so a field's score
means the same everywhere (driver 3); a paid provider's named fields are taken as candidates
whose confidence is the provider's score combined with Numo9's cross-checks.

Providers are registered by key. Which one reads a document is decided per organisation at the
moment the job runs (`providers.for_organisation`): the paid adapter when the platform feature
flag `capture.paid_provider` is on for that organisation **and** it is configured **and** its
region is allowed; otherwise the on-server engine. The provider key is stored on each job.

### The default engine (`onserver`)

- **PDF with a text layer** → pdfplumber words with their boxes (quality 1.0). A page with fewer
  than a handful of words is treated as a scan and OCR'd.
- **Image or scanned page** → rendered with PDFium (pypdfium2, already used for A-06 previews) at
  300 dpi; EXIF orientation applied; **rotation** by Tesseract's orientation detection (OSD) when it
  is confident, **deskew** by a projection-profile search over ±10° (numpy); grayscale and
  autocontrast; then Tesseract 5 with `eng+fra` (word boxes and confidences via pytesseract TSV).
- Runs in the Celery `io` queue (A-08) with a soft time limit per document, retries with backoff
  and a final **"Read failed — enter manually"** state; a timeout never loses the document.
- Password-protected PDFs are refused with a message and never sent anywhere.

### Data-residency rules

1. The default engine processes documents **in the same process and server** as the rest of
   Numo9 (`hel1`); nothing is sent to a third party.
2. A paid provider is a **sub-processor (SP-09)**: it can be used only after the register names the
   provider and its processing region in the same pull request that configures it.
3. Every adapter declares its processing `region`. The setting `NUMO9_CAPTURE_ALLOWED_REGIONS`
   (default `eu`, matching ADR-0002) lists where documents may be sent; an adapter whose region is
   not in the list is **never called** — the on-server engine reads the document instead and the
   job records why. Allowing another region (e.g. `ca`) is a Client decision recorded here and in
   the register.
4. Only the document bytes are sent — no organisation name, user, supplier list or other record;
   the provider's response is stored as the job's raw result in `hel1` like every other record.
5. Logs carry ids, statuses, durations and counts only — never document text, amounts, names or
   numbers read from a document (E-05-T19 tests scan the log output).

### Consequences

- Good: capture works with no external account, no per-page cost and no data leaving the EU
  servers; CI runs everything offline (fixture provider + real Tesseract).
- Good: a Client that wants higher accuracy on photos can turn a paid reader on for chosen
  organisations without any screen changing.
- Bad: Tesseract accuracy on crumpled photos is lower than commercial readers. Mitigation:
  preprocessing, per-field confidence that sends weak fields to the person first, supplier hints
  learned from corrections (T12), the measured fixture accuracy (T18), and the paid option.
- Bad: Tesseract and its language packs are system packages. Mitigation: `tesseract-ocr`,
  `tesseract-ocr-eng`, `tesseract-ocr-fra` in the backend image and the CI job; tests that need the
  binary skip with a reason when it is missing.
- Bad: OCR is CPU-heavy on the single server. Mitigation: the `io` queue's concurrency bounds it;
  rendering is capped at 300 dpi and 10 pages per document.

### Confirmation

- `tests/test_capture_*`: the fixture provider drives the full flow (T04); the on-server engine
  reads the committed synthetic fixture set (T05); the accuracy report over ≥ 50 labelled EN / FR
  documents shows ≥ 80 % field accuracy (T18); the paid adapter is tested with a fake HTTP session
  and refused when its region is not allowed (T20); log output is scanned for document content
  (T19).
- Review: a new provider or region changes this ADR's rule 3 list and the register (SP-09).

## Pros and cons of the options

### Option 1 — interface + on-server default + flagged paid adapters

- Good, because it meets every driver; the paid route is opt-in per organisation.
- Bad, because Numo9 owns the parsers and their maintenance.

### Option 2 — paid cloud reader only

- Good, because of higher accuracy on poor photos and less parser code.
- Bad, because documents leave the EU servers, fees per page, and no offline CI.

### Option 3 — on-server ML model

- Good, because of potentially better layout understanding.
- Bad, because of hardware cost and no training data now.

### Option 4 — Tesseract only

- Good, because of one code path.
- Bad, because it is slower and less exact than the text layer of generated PDFs.

## More information

- Phase plan E-05 card; xero_teardown gaps #32 and #51.
- Revisit when the Client asks for a paid reader (SP-09), or when a labelled set of real
  (anonymised) receipts exists to measure an ML model against the T18 baseline.
