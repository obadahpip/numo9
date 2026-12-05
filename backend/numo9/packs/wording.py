# ruff: noqa: E501 — the wording is prose: one paragraph per line, as stored.
"""Numo9's own engagement report wording (K-06-T04) — version 1, **pending client review**.

Written for Numo9 from scratch: no sentence is taken from the CPA Canada Handbook's illustrative
reports or from any other publisher's template. The standards are named (CSRS 4200, CSRE 2400) as
facts; the wording around them is Numo9's. The client (the practice's signing CPA) reviews and
approves it before it is used for a real engagement; until then every version carries
``review_status = pending_client_review`` and the editor shows it (docs:
``docs/reference/engagement-report-wording.md``, with the open questions for the reviewer).

Placeholders (``numo9.packs.placeholders``): ``legal_name``, ``period_start``, ``period_end``,
``practice_name``, ``signing_accountant``, ``report_date``, ``framework``. Paragraphs are
separated by blank lines; a line starting with ``## `` is a heading.

The seed migration (``0003_numo9_engagement_wording``) publishes these texts as Numo9 v1 (en-ca);
a change of wording is a new migration publishing v2 — published versions never change.
"""

from __future__ import annotations

COMPILATION = """## Compilation engagement report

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
{{ report_date }}"""

NTR = """## Notice to reader

For financial statements of periods that ended before 14 December 2021 (before CSRS 4200 applied).

{{ practice_name }} put together the financial statements of {{ legal_name }} for the period ended {{ period_end }} from the information that management supplied. We have not audited or reviewed these statements, and we have not otherwise tried to confirm that the information is accurate or complete.

Readers should bear in mind that these statements may not be suitable for every purpose.

{{ practice_name }}
{{ signing_accountant }}
{{ report_date }}"""

REVIEW = """## Independent practitioner's review engagement report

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
{{ report_date }}"""

#: (type, name, body) of Numo9 v1.
NUMO9_V1: tuple[tuple[str, str, str], ...] = (
    ("compilation", "Compilation engagement report (CSRS 4200)", COMPILATION),
    ("ntr", "Notice to reader (legacy, periods before CSRS 4200)", NTR),
    ("review", "Review engagement report", REVIEW),
)
