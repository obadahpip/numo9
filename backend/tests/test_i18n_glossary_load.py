"""X-02-T04 — the approved glossary in the fr-CA glossary lint and the TMS (Weblate).

Acceptance: an approved glossary row's ``avoid`` variants fail the fr-CA lint (CI); rows still
in review only warn; the bootstrap uploads the glossary to the TMS glossary component (fake
transport — no live Weblate here).
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from numo9.i18n.tms import GLOSSARY, TMSError, WeblateClient
from tools import glossary_csv, glossary_lint

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "i18n"))

import tms_bootstrap  # type: ignore[import-not-found]  # noqa: E402


def _catalogues(tmp_path: Path, french: str) -> Path:
    (tmp_path / "en-CA.json").write_text(json.dumps({"a": "Purchase order"}), encoding="utf-8")
    fr = tmp_path / "fr-CA.json"
    fr.write_text(json.dumps({"a": french}, ensure_ascii=False), encoding="utf-8")
    return fr


def _approve(monkeypatch: pytest.MonkeyPatch, en_term: str) -> None:
    terms = [
        replace(t, status="approved") if t.en_term == en_term else t for t in glossary_csv.load()
    ]
    monkeypatch.setattr(glossary_csv, "load", lambda path=None: terms)


def test_approved_avoid_variant_fails_the_lint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _approve(monkeypatch, "purchase order")
    fr = _catalogues(tmp_path, "Nouvel ordre d'achat")
    assert glossary_lint.main(["--locale", "fr-CA", "--json", str(fr)]) == 1
    err = capsys.readouterr().err
    assert "ordre d'achat" in err and "bon de commande" in err
    good = _catalogues(tmp_path, "Nouveau bon de commande")
    assert glossary_lint.main(["--locale", "fr-CA", "--json", str(good)]) == 0


def test_draft_rows_only_warn(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    fr = _catalogues(tmp_path, "Nouvel ordre d'achat")
    assert glossary_lint.main(["--locale", "fr-CA", "--json", str(fr)]) == 0
    assert glossary_lint.main(["--locale", "fr-CA", "--json", str(fr), "--with-draft"]) == 0
    captured = capsys.readouterr()
    assert "warning:" in captured.err and "1 draft-glossary warning" in captured.out


def test_variant_matching_is_whole_words() -> None:
    term = glossary_csv.Term(
        id="G9",
        domain="tax",
        en_term="x",
        fr_term="y",
        definition="d",
        source="s",
        status="approved",
        avoid=("date due",),
        notes="",
    )
    (rule,) = glossary_csv.banned_terms([term])
    assert rule.matches("La date  due est passée") == ["date  due"]
    assert rule.matches("une validated duel") == []


class FakeWeblate:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self.components: set[str] = set()

    def __call__(self, method: str, url: str, **kwargs: Any) -> Any:
        self.calls.append((method, url, kwargs))
        status: int = 200
        body: dict[str, Any] = {"ok": True}
        if method == "GET" and "/components/numo9/" in url:
            slug = url.rstrip("/").rsplit("/", 1)[-1]
            status = 200 if slug in self.components else 404
        elif method == "POST" and url.endswith("/components/"):
            self.components.add(kwargs["json"]["slug"])
            status, body = 201, kwargs["json"]
        elif method == "POST" and url.endswith("/file/"):
            body = {"accepted": 478, "count": 478}
        return type(
            "R",
            (),
            {"status_code": status, "content": b"x", "text": "", "json": lambda self: body},
        )()


def test_glossary_component_and_upload_with_fake_weblate() -> None:
    fake = FakeWeblate()
    client = WeblateClient(base_url="https://tms.test", token="t", transport=fake)  # noqa: S106
    client.ensure_glossary()
    client.ensure_glossary()  # idempotent
    posts = [c for c in fake.calls if c[0] == "POST" and c[1].endswith("/components/")]
    assert len(posts) == 1
    assert posts[0][2]["json"]["is_glossary"] is True and posts[0][2]["json"]["vcs"] == "local"
    result = client.upload_glossary(tms_bootstrap.glossary_bytes())
    method, url, kwargs = fake.calls[-1]
    assert url.endswith(f"/translations/numo9/{GLOSSARY.slug}/fr_CA/file/")
    assert kwargs["data"]["method"] == "replace"
    assert b"GST/HST,TPS/TVH" in kwargs["files"]["file"][1]
    assert result["accepted"] == 478


def test_bootstrap_uploads_glossary(monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    fake = FakeWeblate()
    monkeypatch.setenv("NUMO9_TMS_URL", "https://tms.test")
    monkeypatch.setenv("NUMO9_TMS_TOKEN", "t")
    original = WeblateClient.__init__

    def init(self: WeblateClient, *args: Any, **kwargs: Any) -> None:
        original(self, *args, **kwargs)
        self.transport = fake

    monkeypatch.setattr(WeblateClient, "__init__", init)
    assert tms_bootstrap.main(["--glossary-only"]) == 0
    assert "rows uploaded" in capsys.readouterr().out
    assert tms_bootstrap.main(["--glossary-only", "--dry-run"]) == 0
    assert f"{GLOSSARY.slug}/fr_CA/file/" in capsys.readouterr().out


def test_upload_error_is_reported() -> None:
    def broken(method: str, url: str, **kwargs: Any) -> Any:
        return type("R", (), {"status_code": 500, "content": b"x", "text": "boom"})()

    client = WeblateClient(base_url="https://tms.test", token="t", transport=broken)  # noqa: S106
    with pytest.raises(TMSError):
        client.upload_glossary(b"source,target\n")
