"""S-05-T10 — ``make_scale_practice --orgs 500 --lines 100000`` generator, run here on small N.

Acceptance "500 orgs × 100k lines generated" is a staging-sized run; here the same code builds
3 organisations × 40 lines and the test checks the shape the scale run relies on: every
organisation in the practice, posted balanced gap-free journals with Canadian tax codes of its
province, a bank account with statement lines in the expected mix, documents, contacts;
deterministic; the realistic size distribution; refused outside scratch databases.
"""

from __future__ import annotations

import random
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.db.models import Count, Sum

from numo9.banking.models import BankAccount, StatementLine
from numo9.files.models import Document
from numo9.ledger.models import JournalEntry, JournalLine
from numo9.scale import fixtures
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, PracticeAssignment

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NUMO9_ALLOW_FIXTURES", "1")


def run(**options: object) -> str:
    out = StringIO()
    call_command(
        "make_scale_practice",
        "--scratch",
        *[f"--{k.replace('_', '-')}={v}" for k, v in options.items()],
        stdout=out,
    )
    return out.getvalue()


def test_small_scale_run_has_the_full_shape() -> None:
    output = run(orgs=3, lines=40, documents=5, bank_lines=20, contacts=4, seed=7)

    assert "3 organisations, 120 journal lines, 60 bank lines, 15 documents, 12 contacts" in output
    assignments = PracticeAssignment.objects.filter(practice__name="Fixture Scale Practice LLP")
    orgs = Organisation.objects.filter(pk__in=assignments.values("organisation"))
    assert orgs.count() == 3
    for org in orgs:
        with org_context(org):
            entries = JournalEntry.objects.filter(status="posted")
            assert sorted(entries.values_list("number", flat=True)) == list(range(1, 21))
            lines = JournalLine.objects.all()
            assert lines.count() == 40
            totals = lines.aggregate(d=Sum("debit"), c=Sum("credit"))
            assert totals["d"] == totals["c"] and totals["d"] > 0
            codes = set(lines.values_list("tax_code", flat=True))
            provinces = {c.split(".")[1] for c in codes if c.endswith(".standard")}
            assert len(provinces) == 1  # one province per organisation
            assert codes & {f"purchase.{p}.standard" for p in provinces}
            assert BankAccount.objects.filter(display_name="Fixture Chequing").count() == 1
            statuses = dict(StatementLine.objects.values_list("status").annotate(n=Count("id")))
            assert sum(statuses.values()) == 20
            assert statuses.get("matched", 0) == 8  # 40 %
            assert Document.objects.filter(tags__contains=["fixture"]).count() == 5


def test_deterministic_and_extends_the_practice() -> None:
    def names(practice: str) -> list[str]:
        assigned = PracticeAssignment.objects.filter(practice__name=practice)
        return [
            name.split(" ", 1)[1]
            for name in Organisation.objects.filter(pk__in=assigned.values("organisation"))
            .order_by("pk")
            .values_list("name", flat=True)
        ]

    run(orgs=2, lines=10, documents=0, bank_lines=0, contacts=0, seed=3)
    run(orgs=1, lines=10, documents=0, bank_lines=0, contacts=0, seed=3)
    assert len(names("Fixture Scale Practice LLP")) == 3  # the second run extends it
    fixtures.make_scale_practice(
        orgs=2, lines=10, documents=0, bank_lines=0, contacts=0, seed=3, practice_name="Again LLP"
    )
    assert names("Again LLP") == names("Fixture Scale Practice LLP")[:2]  # same seed, same data


def test_realistic_distribution_varies_sizes_within_bounds() -> None:
    rng = random.Random(1)  # noqa: S311
    sizes = [fixtures.org_lines(rng, 100_000, "realistic") for _ in range(400)]
    assert max(sizes) == 100_000 and min(sizes) >= 5_000 - 2
    assert all(size % 2 == 0 for size in sizes)
    full = sum(size == 100_000 for size in sizes) / len(sizes)
    assert 0.18 < full < 0.32  # about a quarter at full size
    assert fixtures.org_lines(rng, 100_000, "flat") == 100_000
    with pytest.raises(ValueError):
        fixtures.org_lines(rng, 10, "huge")


def test_refused_without_scratch_or_outside_debug(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(CommandError, match="--scratch"):
        call_command("make_scale_practice", "--orgs=1")
    monkeypatch.delenv("NUMO9_ALLOW_FIXTURES")
    with pytest.raises(CommandError, match="NUMO9_ALLOW_FIXTURES"):
        run(orgs=1, lines=2)
