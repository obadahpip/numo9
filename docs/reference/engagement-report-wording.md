# Engagement report wording (Numo9 v1)

*K-06-T04 · Status: **pending client review**.*

Numo9 ships three engagement report templates in its **own wording**, written from scratch for
Numo9: Compilation engagement report (CSRS 4200), Notice to reader (legacy variant for periods
before CSRS 4200) and Review engagement report (CSRE 2400). No sentence is taken from the CPA
Canada Handbook's illustrative reports or from any other publisher's template; the standards are
only named. The texts live in `backend/numo9/packs/wording.py` and are published as Numo9 v1 by
migration `packs 0003_numo9_engagement_wording`; this page shows the same texts
(`tests/test_packs_wording.py` checks they match).

Every Numo9 version carries **review status "pending client review"** until the client's signing
CPA approves it; the template editor shows the status. A practice copies a Numo9 version into its
own draft, edits it and publishes its own versions (K-06-T03, T10); a published version never
changes. French wording arrives in Phase 6 (K-06-T12).

## Placeholders

| Placeholder | Filled with |
|---|---|
| `legal_name` | The organisation's legal name (organisation settings; required — gap #55) |
| `period_start`, `period_end` | The pack run's period, as a long date in the report's language |
| `practice_name` | The practice serving the organisation (empty when none) |
| `signing_accountant` | The section option *Signing accountant* (e.g. "Sam Patel, CPA") |
| `report_date` | The section option *Report date* (default: the day the pack is generated) |
| `framework` | The section option *Financial reporting framework* (default: Canadian accounting standards for private enterprises) |

In the editor placeholders are chips; in the stored text they are written `{{ legal_name }}`.
A line starting with `## ` is a heading; paragraphs are separated by blank lines.

## Open questions for the reviewer

1. Location of the practitioner's office: CSRS 4200 reports carry it. Add a `practice_city`
   placeholder (from the practice's address) or type it into the practice's version?
2. Addressee of the review report: "the shareholders" by default — confirm, or "the board of
   directors / members" per entity type.
3. Notice to reader: kept only for comparative or late periods ended before 14 December 2021;
   confirm the practice still needs it.
4. Whether the compilation report should list the statements by name rather than "the
   accompanying financial information".

## Compilation engagement report (CSRS 4200)

Type `compilation` · Numo9 v1 · pending client review

```text
## Compilation engagement report

To the management of {{ legal_name }}

## What we were asked to do

At the request of management, {{ practice_name }} assembled the accompanying financial information of {{ legal_name }} for the period from {{ period_start }} to {{ period_end }}. We did this work as a compilation engagement under Canadian Standard on Related Services (CSRS) 4200, Compilation Engagements.

## How the financial information was put together

We built the financial information from the records, documents and explanations that management gave us, using the basis of accounting that management chose and that is described in Note 1. Management is responsible for that choice, for the accuracy and completeness of what it gave us, and for the financial information itself.

## What a compilation does not include

A compilation is neither an audit nor a review. We did not test or verify what management gave us, and we did not assess whether the financial information follows any accounting framework. For that reason we do not express an audit opinion, a review conclusion or any other assurance on it.

## A word to readers

The financial information follows the basis described in Note 1, which management selected for its own needs. It may not meet the needs of other users. Anyone relying on it should keep its basis and its limits in mind.

{{ practice_name }}
{{ signing_accountant }}
{{ report_date }}
```

## Notice to reader (legacy, periods before CSRS 4200)

Type `ntr` · Numo9 v1 · pending client review

```text
## Notice to reader

For financial statements of periods that ended before 14 December 2021 (before CSRS 4200 applied).

{{ practice_name }} put together the financial statements of {{ legal_name }} for the period ended {{ period_end }} from the information that management supplied. We have not audited or reviewed these statements, and we have not otherwise tried to confirm that the information is accurate or complete.

Readers should bear in mind that these statements may not be suitable for every purpose.

{{ practice_name }}
{{ signing_accountant }}
{{ report_date }}
```

## Review engagement report

Type `review` · Numo9 v1 · pending client review

```text
## Independent practitioner's review engagement report

To the shareholders of {{ legal_name }}

## What we reviewed

{{ practice_name }} reviewed the accompanying financial statements of {{ legal_name }}: the balance sheet as at {{ period_end }}, the statements of income, retained earnings and cash flows for the period from {{ period_start }} to {{ period_end }}, and the notes, including a summary of significant accounting policies.

## What management is responsible for

Management prepares these financial statements and is responsible for presenting them fairly in accordance with {{ framework }}. Management is also responsible for the internal control it considers necessary so that the statements are free from material misstatement, whether caused by fraud or error.

## What we are responsible for

Our job is to give a conclusion on the financial statements based on our review. We carried out the review under Canadian generally accepted standards for review engagements (CSRE 2400), which require us to comply with relevant ethical requirements.

A review consists mainly of asking management and others in the entity questions, performing analytical procedures, and weighing the evidence we obtain. It involves far less work than an audit carried out under Canadian generally accepted auditing standards, and it gives less assurance. We therefore do not express an audit opinion on these financial statements.

## Our conclusion

Our review did not bring anything to our attention that leads us to think these financial statements fail to present fairly, in all material respects, the financial position of {{ legal_name }} as at {{ period_end }}, or its results of operations and its cash flows for the period then ended, in accordance with {{ framework }}.

{{ practice_name }}
{{ signing_accountant }}
{{ report_date }}
```
