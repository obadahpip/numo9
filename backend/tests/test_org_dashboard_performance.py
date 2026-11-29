"""K-05-T10 — performance budget: the organisation home loads in < 1.5 s on the fixture org.

The fixture organisation is the dashboard's (``org_dashboard_helpers``: bills, payments, a
holdback, supplier credits, chequing and petty cash) with a **100,000-line general ledger** added
over the year (10,000 posted entries of 10 lines across 40 accounts, the bank and petty cash
accounts among them — the K-01 report-seed shape, inserted with ``generate_series`` as drafts,
then posted with the next numbers). The owner opens the home as the browser does: the layout,
then every widget of it — the widgets load in parallel, so the page time is the layout plus the
slowest widget. The slowest of three page loads stays under 1.5 s, and each widget answers 200.
The k6 load test is ``tools/perf/k6/org-dashboard.js`` (``make perf-org-dashboard``).
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from django.db import connection
from django.test import Client

from numo9.ledger.models import JournalLine, JournalSequence
from numo9.tenancy.context import org_context
from tests.ledger_helpers import account
from tests.org_dashboard_helpers import dashboard_books
from tests.test_ledger_trial_balance_performance import LINES_PER_ENTRY

pytestmark = pytest.mark.django_db
BUDGET_SECONDS = 1.5
ENTRIES = 10_000
SUBTYPES = ("current_asset", "current_liability", "revenue", "operating_expense")

INSERT_ENTRIES = """
INSERT INTO ledger_journalentry (public_id, organisation_id, created_at, updated_at, date, type,
    status, source_type, source_id, narration, book_scope)
SELECT md5(%(seed)s || n)::uuid, %(org)s, now(), now(), DATE '2025-08-01' + (n %% 365),
       'manual', 'draft', '', '', 'Dashboard perf entry ' || n, 'both'
FROM generate_series(1, %(entries)s) AS n
"""

INSERT_LINES = """
INSERT INTO ledger_journalline (organisation_id, entry_id, line_no, account_id, debit, credit,
    book, tracking, description, tax_code, created_at, updated_at)
SELECT e.organisation_id, e.id, l.line_no,
       (%(accounts)s::bigint[])[1 + ((e.id * 7 + l.line_no * 13) %% %(account_count)s)],
       CASE WHEN l.line_no %% 2 = 1 THEN amount ELSE 0 END,
       CASE WHEN l.line_no %% 2 = 0 THEN amount ELSE 0 END,
       'both', '{}'::jsonb, '', '', now(), now()
FROM ledger_journalentry e
CROSS JOIN generate_series(1, %(per_entry)s) AS l(line_no)
CROSS JOIN LATERAL (
    SELECT ((e.id * 31 + ((l.line_no + 1) / 2) * 17) %% 500000 + 1) / 100.0 AS amount
) a
WHERE e.organisation_id = %(org)s AND e.status = 'draft' AND e.narration LIKE 'Dashboard perf%%'
"""

POST_ENTRIES = """
UPDATE ledger_journalentry e
   SET status = 'posted', number = %(start)s + n.rank, posted_at = now()
  FROM (SELECT id, row_number() OVER (ORDER BY id) AS rank
          FROM ledger_journalentry
         WHERE organisation_id = %(org)s AND status = 'draft'
           AND narration LIKE 'Dashboard perf%%') n
 WHERE e.id = n.id
"""


def _ledger(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        accounts = [
            *(
                account(org, f"P{n:03d}", f"Perf account {n}", subtype=SUBTYPES[n % len(SUBTYPES)])
                for n in range(36)
            ),
            books["bank"].gl_account,
            books["petty"].gl_account,
            books["expense"],
        ]
        sequence = JournalSequence.objects.get(organisation=org)
        start = sequence.next_number - 1
        params = {
            "org": org.pk,
            "seed": f"dashboard-perf-{org.pk}-",
            "entries": ENTRIES,
            "per_entry": LINES_PER_ENTRY,
            "accounts": [a.pk for a in accounts],
            "account_count": len(accounts),
            "start": start,
        }
        with connection.cursor() as cursor:
            cursor.execute(INSERT_ENTRIES, params)
            cursor.execute("ANALYZE ledger_journalentry")
            cursor.execute(INSERT_LINES, params)
            cursor.execute(POST_ENTRIES, params)
            cursor.execute("ANALYZE ledger_journalentry")
            cursor.execute("ANALYZE ledger_journalline")
        JournalSequence.objects.filter(pk=sequence.pk).update(next_number=start + ENTRIES + 1)
        posted = JournalLine.objects.filter(entry__status="posted").count()
        assert posted >= ENTRIES * LINES_PER_ENTRY, posted


def test_home_under_budget_on_the_fixture_org() -> None:
    books = dashboard_books()
    _ledger(books)
    from django.core.cache import cache

    client = Client()
    client.force_login(books["owner"])
    base = f"/api/v1/o/{books['org'].public_id}/dashboard"
    pages = []
    for attempt in range(3):
        cache.clear()  # no warm widget caches: every load computes its figures
        started = time.perf_counter()
        layout = client.get(base)
        layout_time = time.perf_counter() - started
        assert layout.status_code == 200
        keys = [w["key"] for w in layout.json()["widgets"]]
        widget_times = {}
        for key in keys:
            begun = time.perf_counter()
            answer = client.get(f"{base}/widgets/{key}")
            widget_times[key] = time.perf_counter() - begun
            assert answer.status_code == 200, (key, answer.content[:200])
        page = layout_time + max(widget_times.values())
        slowest = max(widget_times, key=widget_times.__getitem__)
        print(
            f"load {attempt + 1}: layout {layout_time:.3f} s, slowest widget {slowest} "
            f"{widget_times[slowest]:.3f} s, page {page:.3f} s, all widgets in series "
            f"{sum(widget_times.values()):.3f} s"
        )
        pages.append(page)
    assert max(pages) < BUDGET_SECONDS, pages
