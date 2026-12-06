"""P-06-T18 — security of tax-payment providers: credentials encrypted, provider call logs
redacted, semgrep rules (.semgrep/numo9-taxproviders.yml, run in CI) mirrored here with ast.
Acceptance: the scan is clean."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest
import yaml
from django.db import connection
from django.test import override_settings

from numo9.audit.models import AuditEvent
from numo9.taxproviders.adapters.production import provider_settings
from numo9.taxproviders.calls import call
from numo9.taxproviders.models import ProviderAccount, ProviderCall
from numo9.taxproviders.secrets import credentials, webhook_secret
from numo9.taxproviders.webhooks import secret_for
from numo9.tenancy.context import org_context
from tests.taxprovider_helpers import FakeProvider, org, request

REPO = Path(__file__).resolve().parents[2]
SOURCES = [REPO / "backend" / "numo9" / "taxproviders", REPO / "backend" / "numo9" / "taxpayments"]
RULES = REPO / ".semgrep" / "numo9-taxproviders.yml"
SECRET_ATTR = re.compile(
    r"^(credentials|webhook_secret|client_secret|api_key|token|secret|private_key|password)$"
)
SECRET_FIELD = re.compile(r"^.*(credential|secret|token|password|api_key|private_key).*$")
LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical"}
WEBHOOK_SECRET = "whsec_live_0123456789abcdef"  # noqa: S105 (test fixture)
ENV_SECRET = "env-secret"  # noqa: S105 (test fixture)


def raw(table: str, column: str, pk: int) -> str:
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT {column} FROM {table} WHERE id = %s", [pk])  # noqa: S608
        return str(cursor.fetchone()[0])


@pytest.mark.django_db
def test_credentials_and_webhook_secret_are_encrypted_and_masked_in_audit() -> None:
    row = ProviderAccount.objects.create(
        provider_key="production",
        environment="sandbox",
        base_url="https://sandbox.provider.example",
        credentials=json.dumps({"token": "tok_live_9f8e7d6c5b4a"}),
        webhook_secret=WEBHOOK_SECRET,
    )
    for column in ("credentials", "webhook_secret"):
        stored = raw("taxproviders_provideraccount", column, row.pk)
        assert stored.startswith("n9e1:")
        assert "tok_live" not in stored and "whsec_live" not in stored
    event = AuditEvent.objects.unscoped(reason="platform record's audit event (test)").get(
        action="taxproviders.provideraccount.created"
    )
    text = json.dumps(event.changes)
    assert "tok_live" not in text and "whsec_live" not in text
    assert event.changes["credentials"][1] == {"masked": True}
    # the one reader: the account wins over the environment
    assert credentials("production") == {"token": "tok_live_9f8e7d6c5b4a"}
    with override_settings(NUMO9_TAXPAY_WEBHOOK_SECRET_PRODUCTION=ENV_SECRET):
        assert secret_for("production") == webhook_secret("production") == row.webhook_secret
        values = provider_settings()
    assert (values["url"], values["token"]) == (
        "https://sandbox.provider.example",
        "tok_live_9f8e7d6c5b4a",
    )
    row.active = False
    row.save()
    with override_settings(NUMO9_TAXPAY_WEBHOOK_SECRET_PRODUCTION=ENV_SECRET):
        assert secret_for("production") == ENV_SECRET


@pytest.mark.django_db
def test_provider_logs_are_redacted() -> None:
    a = org()
    secret_request = {
        "payment": json.loads(json.dumps(request(a).__dict__, default=str)),
        "credentials": {"client_secret": "cs_live_abc123", "api_key": "ak_live_456"},
        "authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln",
        "payer_bank": {"transit": "54321", "institution": "003", "account": "7654321"},
    }
    provider = FakeProvider()
    call(provider, "quote", lambda: {"ok": True}, organisation=a, request=secret_request)
    with org_context(a):
        row = ProviderCall.objects.get()
    stored = json.dumps(row.request)
    for secret in ("cs_live", "ak_live", "eyJhbGci", "7654321", "54321"):
        assert secret not in stored, secret
    assert raw("taxproviders_providercall", "response", row.pk).startswith("n9e1:")


def test_semgrep_rules_declared_and_run_in_ci() -> None:
    rules = yaml.safe_load(RULES.read_text(encoding="utf-8"))["rules"]
    assert {rule["id"] for rule in rules} == {
        "numo9-taxprovider-no-secret-in-logs",
        "numo9-taxprovider-call-log-redacted",
        "numo9-taxprovider-secret-field-encrypted",
    }
    assert all(rule["severity"] == "ERROR" for rule in rules)
    assert "--config .semgrep/" in (REPO / ".github/workflows/security.yml").read_text()


# ---- the rules with ast (runs without semgrep installed) ------------------------------------


def _names(node: ast.AST) -> list[str]:
    found: list[str] = []
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute):
            found.append(child.attr)
        elif isinstance(child, ast.Name):
            found.append(child.id)
    return found


def offences(source: str, *, models_file: bool = False) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            func = node.func
            logging_call = (isinstance(func, ast.Attribute) and func.attr in LOG_METHODS) or (
                isinstance(func, ast.Name) and func.id == "print"
            )
            if logging_call and any(
                SECRET_ATTR.match(name) for arg in node.args for name in _names(arg)
            ):
                out.append((node.lineno, "secret-in-logs"))
            if isinstance(func, ast.Name) and func.id == "ProviderCall":
                for keyword in node.keywords:
                    if keyword.arg == "request" and "redact" not in _names(keyword.value):
                        out.append((node.lineno, "call-log-redacted"))
        if isinstance(node, ast.Raise) and node.exc is not None:
            exc = node.exc
            args = exc.args if isinstance(exc, ast.Call) else []
            if any(SECRET_ATTR.match(name) for arg in args for name in _names(arg)):
                out.append((node.lineno, "secret-in-logs"))
        if models_file and isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            func = node.value.func
            if (
                isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id == "models"
                and any(isinstance(t, ast.Name) and SECRET_FIELD.match(t.id) for t in node.targets)
            ):
                out.append((node.lineno, "secret-field-encrypted"))
    return out


def test_rule_mirror_catches_leaks() -> None:
    bad = """
logger.info("creds %s", account.credentials)
print(self.token)
raise ValueError(row.webhook_secret)
ProviderCall(organisation=org, request=request)
"""
    assert [kind for _line, kind in offences(bad)] == [
        "secret-in-logs",
        "secret-in-logs",
        "secret-in-logs",
        "call-log-redacted",
    ]
    assert offences("api_token = models.CharField(max_length=9)", models_file=True) == [
        (1, "secret-field-encrypted")
    ]
    good = """
logger.info("provider %s answered", provider.key)
ProviderCall(organisation=org, request=redact(request) if request is not None else {})
credentials = EncryptedField(blank=True)
"""
    assert offences(good, models_file=True) == []


def test_codebase_scan_is_clean() -> None:
    found = {
        str(path.relative_to(REPO)): offences(
            path.read_text(encoding="utf-8"), models_file=path.name == "models.py"
        )
        for root in SOURCES
        for path in root.rglob("*.py")
    }
    assert {name: hits for name, hits in found.items() if hits} == {}
