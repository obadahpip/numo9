"""M-01-T07 — log / Sentry scrubber for SIN and bank patterns, in logs, exceptions and audit diffs;
semgrep rule "no SIN in logger calls".

Acceptance: a test logs a SIN → the captured log contains the mask only. Also: the worker's bank
details in their entry order (institution-transit-account) are scrubbed; the standard-library
``ScrubbingFilter`` scrubs a record before a handler without the scrubbing formatter (message,
arguments, extra, exception text) and is installed on the project's console handler; a traceback
raised with a SIN is scrubbed; a Sentry event carrying a worker payload is scrubbed; a SIN typed
into a worker's free-text field is scrubbed from the audit diff; a termination reason is stored
scrubbed; the custom semgrep rules exist with ERROR severity and run in CI, and the same rules
(Python ``ast`` version) find nothing in backend/numo9.
"""

from __future__ import annotations

import ast
import datetime as dt
import io
import json
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
import structlog
import yaml
from django.conf import settings

from numo9.audit.models import AuditEvent
from numo9.people import lifecycle
from numo9.security.logging import SHARED_PROCESSORS, formatter_processors
from numo9.security.scrubbing import REDACTED, ScrubbingFilter, scrub_text, sentry_before_send
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import SIN_A, worker

REPO = Path(__file__).resolve().parents[2]
SIN_SPACED = "046 454 286"
BANK_ENTRY = "003-12345-0004521"  # institution-transit-account, as the worker form takes it


@pytest.fixture
def captured() -> Iterator[tuple[logging.Logger, io.StringIO]]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            processors=formatter_processors(json=True), foreign_pre_chain=SHARED_PROCESSORS
        )
    )
    logger = logging.getLogger("numo9.test.people_scrub")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    yield logger, stream
    logger.removeHandler(handler)


@pytest.fixture
def bare() -> Iterator[tuple[logging.Logger, io.StringIO]]:
    """A plain handler (no scrubbing formatter) protected only by the filter."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(message)s|%(worker_sin)s"))
    handler.addFilter(ScrubbingFilter())
    logger = logging.getLogger("numo9.test.people_filter")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    yield logger, stream
    logger.removeHandler(handler)


def test_logged_sin_shows_mask_only(captured: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = captured
    logger.info("Saving worker with SIN %s and %s", SIN_SPACED, SIN_A)
    logger.info("Direct deposit %s", BANK_ENTRY)
    text = stream.getvalue()
    assert SIN_A not in text and SIN_SPACED not in text and "0004521" not in text
    assert text.count(REDACTED) == 3


def test_filter_scrubs_before_any_handler(bare: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = bare
    logger.info("SIN %s", SIN_A, extra={"worker_sin": SIN_A})
    logger.info("bank %s", BANK_ENTRY, extra={"worker_sin": ""})
    text = stream.getvalue()
    assert SIN_A not in text and "0004521" not in text
    assert text.splitlines() == [f"SIN {REDACTED}|{REDACTED}", f"bank {REDACTED}|"]


def test_project_handler_has_the_filter() -> None:
    console = settings.LOGGING["handlers"]["console"]
    assert console["filters"] == ["scrub"]
    assert settings.LOGGING["filters"]["scrub"]["()"].endswith("ScrubbingFilter")


def test_traceback_is_scrubbed(captured: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = captured
    try:
        raise ValueError(f"cannot pay {SIN_SPACED} to {BANK_ENTRY}")
    except ValueError:
        logger.exception("pay run failed")
    text = stream.getvalue()
    assert "ValueError" in text and SIN_SPACED not in text and BANK_ENTRY not in text


def test_sentry_event_with_worker_payload() -> None:
    event = {
        "request": {"data": {"sin": SIN_A, "bank_account": "0004521", "city": "Toronto"}},
        "exception": {"values": [{"value": f"duplicate {SIN_A}"}]},
        "extra": {"note": f"transit/institution/account {BANK_ENTRY}"},
    }
    cleaned = json.dumps(sentry_before_send(event))
    assert SIN_A not in cleaned and "0004521" not in cleaned and "Toronto" in cleaned


@pytest.mark.django_db
def test_audit_diff_free_text_is_scrubbed() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    maya = worker(org, address_line2=f"SIN {SIN_SPACED}")
    with org_context(org):
        lifecycle.activate(maya)
        lifecycle.terminate(maya, dt.date(2026, 6, 30), f"typo: SIN {SIN_A}")
        [period] = lifecycle.periods(maya)
        events = AuditEvent.objects.filter(object_type="people.Worker")
        text = json.dumps([e.changes for e in events])
    assert SIN_A not in text and SIN_SPACED not in text
    assert f"SIN {REDACTED}" in text
    assert period.termination_reason == f"typo: SIN {REDACTED}"


def test_scrub_text_keeps_ordinary_numbers() -> None:
    for text in ("Invoice 1001 for 2,400.00", "E-0007 hired 2026-01-05", "Postal code M5H 3T4"):
        assert scrub_text(text) == text


def test_semgrep_rules_declared_and_run_in_ci() -> None:
    rules = yaml.safe_load((REPO / ".semgrep" / "numo9-pii.yml").read_text())["rules"]
    assert {r["id"] for r in rules} == {
        "numo9-no-sin-or-bank-field-in-logs",
        "numo9-no-plain-pii-in-logs",
        "numo9-no-sin-or-bank-field-in-exceptions",
        "numo9-no-plain-pii-in-exceptions",
    }
    assert {r["severity"] for r in rules} == {"ERROR"}
    assert "--config .semgrep/" in (REPO / ".github/workflows/security.yml").read_text()


# The semgrep rules, applied with ast (runs without semgrep installed).
FIELDS = {"sin", "bank_institution", "bank_transit", "bank_account"}
PLAIN = {"plain_sin", "plain_bank"}
LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical", "log"}


def _leaks(node: ast.AST, fields: bool) -> bool:
    for inner in ast.walk(node):
        if fields and isinstance(inner, ast.Attribute) and inner.attr in FIELDS:
            return True
        if isinstance(inner, ast.Call):
            func = inner.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name in PLAIN:
                return True
    return False


def offences(source: str, fields: bool = True) -> list[int]:
    """Lines leaking PII: field reads (people / payroll code only — other apps have unrelated
    ``bank_account`` foreign keys, as the semgrep ``paths``) and plain_* calls (everywhere)."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            func = node.func
            is_log = isinstance(func, ast.Attribute) and func.attr in LOG_METHODS
            is_print = isinstance(func, ast.Name) and func.id == "print"
            if (is_log or is_print) and any(
                _leaks(a, fields) for a in [*node.args, *node.keywords]
            ):
                found.append(node.lineno)
        if isinstance(node, ast.Raise) and node.exc is not None and _leaks(node.exc, fields):
            found.append(node.lineno)
    return sorted(found)


def test_rule_mirror_catches_leaks() -> None:
    bad = (
        "logger.info('s %s', worker.sin)\n"
        "print(worker.bank_account)\n"
        "log.error(pii.plain_sin(w))\n"
        "raise ValueError(f'{w.sin}')\n"
        "logger.info('ok %s', worker.sin_last3)\n"
        "x = compact(worker.sin)\n"
    )
    assert offences(bad) == [1, 2, 3, 4]


def test_codebase_has_no_pii_in_logs_or_exceptions() -> None:
    package = REPO / "backend" / "numo9"
    found = [
        f"{path.relative_to(package)}:{line}"
        for path in package.rglob("*.py")
        if "migrations" not in path.parts
        for line in offences(path.read_text(), fields=bool({"people", "payroll"} & set(path.parts)))
    ]
    assert found == []
