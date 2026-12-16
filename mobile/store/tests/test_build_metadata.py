"""Y-04-T12: the store metadata builder — limits, platform rules and generated folders."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

STORE = Path(__file__).resolve().parents[1]


def _module() -> Any:
    spec = importlib.util.spec_from_file_location("build_metadata", STORE / "build_metadata.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


bm = _module()


@pytest.fixture
def listing(tmp_path: Path) -> Path:
    target = tmp_path / "listing"
    shutil.copytree(STORE / "listing", target)
    return target


def _edit(listing: Path, locale: str, store: str, key: str, value: str) -> None:
    path = listing / f"{locale}.json"
    data = json.loads(path.read_text("utf-8"))
    data[store][key] = value
    path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")


def test_the_committed_copy_passes_and_the_folders_are_up_to_date() -> None:
    files, errors = bm.render()
    assert errors == []
    assert bm.stale(files) == []
    for locale in ("en-CA", "fr-CA"):
        for name in ("name", "subtitle", "keywords", "promotional_text", "description"):
            assert f"{locale}/{name}.txt" in files
        for name in ("title", "short_description", "full_description", "changelogs/default"):
            assert f"android/{locale}/{name}.txt" in files


def test_platform_phrases_are_filled_per_store() -> None:
    files, _ = bm.render()
    apple = files["en-CA/description.txt"]
    google = files["android/en-CA/full_description.txt"]
    assert "Face ID or Touch ID" in apple and "Face ID" not in google
    assert "fingerprint" in google
    assert "{" not in apple + google
    assert "iPhone and iPad" in files["en-CA/release_notes.txt"]
    assert "Android" in files["android/en-CA/changelogs/default.txt"]
    assert "empreinte digitale" in files["android/fr-CA/full_description.txt"]


@pytest.mark.parametrize(
    ("store", "key", "limit"),
    [
        ("appStore", "name", 30),
        ("appStore", "subtitle", 30),
        ("appStore", "keywords", 100),
        ("appStore", "promotionalText", 170),
        ("play", "title", 30),
        ("play", "shortDescription", 80),
        ("play", "fullDescription", 4000),
        ("play", "changelog", 500),
    ],
)
def test_limits(listing: Path, store: str, key: str, limit: int) -> None:
    filler = "a" * limit
    if key == "keywords":  # distinct keywords, exactly `limit` characters with the commas
        filler = ",".join(f"k{i:03d}" for i in range(20))
        filler += "x" * (limit - len(filler))
    _edit(listing, "fr-CA", store, key, filler)
    _, errors = bm.render(listing)
    assert not [e for e in errors if f"{store}.{key}" in e], errors  # exactly at the limit: fine
    _edit(listing, "fr-CA", store, key, filler + "b")
    _, errors = bm.render(listing)
    assert f"fr-CA {store}.{key}: {limit + 1} characters, limit {limit}" in errors


def test_other_platform_names_are_refused(listing: Path) -> None:
    _edit(listing, "en-CA", "appStore", "promotionalText", "Also on Android.")
    _edit(listing, "en-CA", "play", "shortDescription", "Unlock with Face ID.")
    _, errors = bm.render(listing)
    assert any("appStore.promotionalText: names the other platform" in e for e in errors)
    assert any("play.shortDescription: names the other platform" in e for e in errors)


def test_keyword_rules(listing: Path) -> None:
    _edit(listing, "en-CA", "appStore", "keywords", "invoice, receipt,invoice,,Numo9")
    _, errors = bm.render(listing)
    joined = "\n".join(errors)
    for fragment in ("no spaces after commas", "repeats", "empty keyword", "indexed already"):
        assert fragment in joined


def test_empty_missing_unknown_and_placeholder(listing: Path) -> None:
    path = listing / "en-CA.json"
    data = json.loads(path.read_text("utf-8"))
    data["appStore"]["subtitle"] = ""
    del data["play"]["changelog"]
    data["play"]["video"] = "x"
    data["appStore"]["releaseNotes"] = "New in {version}"
    data["urls"]["privacy"] = "http://insecure.example"
    path.write_text(json.dumps(data), "utf-8")
    _, errors = bm.render(listing)
    assert "en-CA appStore.subtitle: empty" in errors
    assert "en-CA play.changelog: missing" in errors
    assert "en-CA play.video: unknown field" in errors
    assert "en-CA appStore.releaseNotes: unresolved {version}" in errors
    assert any(e.startswith("en-CA urls.privacy: must be an https URL") for e in errors)


def test_check_reports_stale_missing_and_stray_files(tmp_path: Path) -> None:
    files, _ = bm.render()
    root = tmp_path / "metadata"
    for name, content in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(content, "utf-8")
    assert bm.stale(files, root) == []
    (root / "en-CA/name.txt").write_text("Edited by hand", "utf-8")
    (root / "fr-CA/subtitle.txt").unlink()
    (root / "en-CA/apple_tv_privacy_policy.txt").write_text("x", "utf-8")
    problems = bm.stale(files, root)
    assert "en-CA/name.txt: out of date (run build_metadata.py)" in problems
    assert "fr-CA/subtitle.txt: missing (run build_metadata.py)" in problems
    assert (
        "en-CA/apple_tv_privacy_policy.txt: not generated from the listing (remove it)" in problems
    )


def test_generated_files_have_no_final_newline() -> None:
    for path in (STORE / "metadata").rglob("*.txt"):
        assert not path.read_text("utf-8").endswith("\n"), path


def test_french_uses_canadian_typography() -> None:
    files, _ = bm.render()
    text = files["fr-CA/description.txt"]
    assert " :" not in text  # a normal space before the colon would break the line
    assert " :" in text
    assert "'" not in text  # typographic apostrophe only
    for term in ("talons de paie", "feuillets T4", "indemnité de vacances", "TPS/TVH"):
        assert term.lower() in text.lower()


def test_play_account_deletion_url(listing: Path) -> None:
    """Y-04-T08: the Play listing's account-deletion URL is the web page of the same request as
    the app's Settings › Delete my account (frontend /account/delete, POST
    /api/v1/support/account-deletion); https and present in both languages."""
    files, errors = bm.render()
    assert errors == []
    for locale in ("en-CA", "fr-CA"):
        assert files[f"android/{locale}/account_deletion_url.txt"] == (
            "https://app.numo9.ca/account/delete"
        )
    assert (STORE.parents[1] / "frontend/src/app/account/delete/page.tsx").exists()
    path = listing / "fr-CA.json"
    data = json.loads(path.read_text("utf-8"))
    del data["urls"]["accountDeletion"]
    path.write_text(json.dumps(data), "utf-8")
    _, errors = bm.render(listing)
    assert any(e.startswith("fr-CA urls.accountDeletion: must be an https URL") for e in errors)
