"""scripts/i18n/export_mobile.py — the mobile catalogues and their gate (X-01-T25)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from tools import check_icu, i18n_report

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "i18n"))

import export_mobile  # type: ignore[import-not-found,unused-ignore]  # noqa: E402


def write(path: Path, data: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def sources(tmp_path: Path) -> Path:
    write(
        tmp_path / "m" / "en-CA.json",
        {"auth": {"login": "Sign in"}, "sales": {"x": "Invoice"}, "common": {"brand": "Numo9"}},
    )
    write(
        tmp_path / "m" / "fr-CA.json",
        {"auth": {"login": "Sign in"}, "sales": {"x": "Facture"}, "common": {"brand": "Numo9"}},
    )
    write(
        tmp_path / "config.json", {"locales": ["en-CA", "fr-CA"], "namespaces": ["auth", "common"]}
    )
    return tmp_path


def test_export_copies_the_configured_namespaces_unchanged(sources: Path) -> None:
    out = sources / "locales"
    args = [
        "--config",
        str(sources / "config.json"),
        "--messages",
        str(sources / "m"),
        "--out",
        str(out),
    ]
    assert export_mobile.main([*args, "--check"]) == 1  # nothing exported yet
    assert export_mobile.main(args) == 0
    assert json.loads((out / "fr-CA.json").read_text("utf-8")) == {
        "auth": {"login": "Sign in"},
        "common": {"brand": "Numo9"},
    }
    assert export_mobile.main([*args, "--check"]) == 0


def test_missing_key_gate_covers_mobile(sources: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = sources / "locales"
    export_mobile.main(
        [
            "--config",
            str(sources / "config.json"),
            "--messages",
            str(sources / "m"),
            "--out",
            str(out),
        ]
    )
    monkeypatch.setattr(i18n_report, "MOBILE_DIR", out)
    report = i18n_report.build_report(["mobile"])[0]
    # "Sign in" is untranslated; "Numo9" (common.brand) is identical by design — reviewed in
    # i18n/same-in-french.json, the same rule as the frontend surface.
    assert (report.total, report.missing) == (2, 1)
    assert i18n_report.main(["--surface", "mobile", "--fail-on-missing"]) == 1


def test_unknown_namespace_is_refused(sources: Path) -> None:
    write(sources / "config.json", {"locales": ["en-CA"], "namespaces": ["nope"]})
    with pytest.raises(SystemExit, match="no namespace nope"):
        export_mobile.export(
            json.loads((sources / "config.json").read_text("utf-8")), sources / "m"
        )


def test_committed_mobile_catalogues_are_current_and_valid() -> None:
    assert export_mobile.main(["--check"]) == 0
    english = check_icu._flatten(
        json.loads((ROOT / "mobile/locales/en-CA.json").read_text("utf-8"))
    )
    assert check_icu.check_json(ROOT / "mobile/locales/fr-CA.json", english) == []
