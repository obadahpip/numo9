"""W-01-T35 — security of the public API credentials: the semgrep rules (``.semgrep/numo9-api-
keys.yml``) and gitleaks rules (``.gitleaks.toml``: ``numo9-api-key``, ``numo9-webhook-signing-
secret``) exist with the right severity and patterns, the same checks (Python ``ast`` / regex
versions) find nothing in the repository, the scrubber-independent request log never stores a key,
and every audit event written through the API carries the credential (``api_client_id``)."""

from __future__ import annotations

import ast
import re
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.public_api.keys import LEAK_PATTERN
from numo9.tenancy.context import org_context
from tests.public_api_helpers import bearer, issue_key, org_and_owner

REPO = Path(__file__).resolve().parents[2]
SECRET_NAMES = {"plain", "plain_key", "client_secret", "signing_secret", "secret", "new_secret"}
SECRET_FIELDS = {"secret", "previous_secret", "key_hash", "plain", "client_secret"}
LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical", "log"}


def test_semgrep_rules_exist_with_error_severity() -> None:
    rules = yaml.safe_load((REPO / ".semgrep" / "numo9-api-keys.yml").read_text())["rules"]
    ids = {rule["id"]: rule for rule in rules}
    assert set(ids) >= {
        "numo9-no-api-key-in-logs",
        "numo9-no-secret-attribute-in-logs",
        "numo9-no-authorization-header-in-logs",
        "numo9-no-api-key-in-exception",
        "numo9-no-hardcoded-live-api-key",
    }
    assert all(rule["severity"] == "ERROR" for rule in rules)
    assert "--config .semgrep/" in (REPO / ".github" / "workflows" / "security.yml").read_text()


def test_gitleaks_rules_match_real_keys_only() -> None:
    config = tomllib.loads((REPO / ".gitleaks.toml").read_text())
    rules = {rule["id"]: rule for rule in config["rules"]}
    key_rule = re.compile(rules["numo9-api-key"]["regex"])
    hook_rule = re.compile(rules["numo9-webhook-signing-secret"]["regex"])
    real = "n9_live_Ab3dE5fG_" + "x" * 43
    assert key_rule.search(f'API_KEY = "{real}"')
    assert key_rule.search("n9_test_Ab3dE5fG_" + "y" * 43)
    assert not key_rule.search("n9_live_Ab3dE5fG…")  # the displayed prefix is not a secret
    assert hook_rule.search("whsec_" + "z" * 43) and not hook_rule.search("whsec_example")
    assert re.fullmatch(LEAK_PATTERN, real)  # the same shape keys.generate() produces


def _tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files"],  # noqa: S607 — git from PATH, as in CI
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return [REPO / name for name in out if not name.endswith((".png", ".svg", ".mo", ".lock"))]


def test_no_api_key_or_webhook_secret_in_tracked_files() -> None:
    pattern = re.compile(rf"\b{LEAK_PATTERN}\b|\bwhsec_[A-Za-z0-9_-]{{43}}\b")
    found = []
    for path in _tracked_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        if pattern.search(text):
            found.append(str(path.relative_to(REPO)))
    assert found == []


def _logged_secrets(tree: ast.AST) -> list[int]:
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        is_log = isinstance(func, ast.Attribute) and func.attr in LOG_METHODS
        is_print = isinstance(func, ast.Name) and func.id == "print"
        if not (is_log or is_print):
            continue
        for argument in [*node.args, *(k.value for k in node.keywords)]:
            for inner in ast.walk(argument):
                if isinstance(inner, ast.Name) and inner.id in SECRET_NAMES:
                    lines.append(node.lineno)
                if isinstance(inner, ast.Attribute) and inner.attr in SECRET_FIELDS:
                    lines.append(node.lineno)
    return lines


def test_no_logged_secrets_in_the_backend() -> None:
    found = {}
    for path in (REPO / "backend" / "numo9").rglob("*.py"):
        lines = _logged_secrets(ast.parse(path.read_text(encoding="utf-8")))
        if lines:
            found[str(path.relative_to(REPO))] = lines
    assert found == {}


def test_the_ast_check_catches_a_leak() -> None:
    sample = (
        "logger.info('created %s', plain)\nprint(endpoint.secret)\nlogger.info('ok', key.prefix)"
    )
    assert _logged_secrets(ast.parse(sample)) == [1, 2]


@pytest.mark.django_db
def test_audit_events_written_by_the_api_carry_the_credential() -> None:
    org, owner = org_and_owner()
    key, plain = issue_key(org, ["accounting:read", "accounting:write"], created_by=owner)
    made = Client().post(
        "/api/public/v1/contacts",
        {"display_name": "Harbour Café", "roles": ["customer"]},
        content_type="application/json",
        headers=bearer(plain),
    )
    assert made.status_code == 201, made.content
    with org_context(org):
        events = list(AuditEvent.objects.filter(object_id=made.json()["id"]))
    assert events
    for event in events:
        client: dict[str, Any] = event.meta["api_client"]
        assert client == {"kind": "api_key", "id": str(key.public_id), "name": "Integration"}
        assert event.actor_user_id == owner.pk  # the key creator; the credential is in meta
        assert plain not in repr(event.meta)
