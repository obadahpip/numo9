"""scripts/i18n/upload_screenshots.py — screenshot context into the TMS (X-01-T24).

The Playwright capture (frontend/e2e/i18n-screenshot-context.spec.ts) is not run here; this
covers the upload of its manifest against a recorded Weblate API.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any
from unittest import mock

import pytest

from numo9.i18n.tms import WeblateClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "i18n"))

import upload_screenshots  # type: ignore[import-not-found,unused-ignore]  # noqa: E402


@pytest.fixture
def manifest(tmp_path: Path) -> Path:
    (tmp_path / "o_acme_sales.png").write_bytes(b"\x89PNG sales")
    (tmp_path / "login.png").write_bytes(b"\x89PNG login")
    data = {
        "routes": [
            {
                "route": "/o/acme/sales",
                "png": "o_acme_sales.png",
                "keys": ["sales.title", "shell.save"],
            },
            {"route": "/login", "png": "login.png", "keys": ["auth.login.title", "shell.save"]},
            {"route": "/empty", "png": "missing.png", "keys": []},
        ],
        "coverage": {"covered": 3, "total": 4},
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_coverage_and_dry_run(manifest: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert upload_screenshots.coverage(json.loads(manifest.read_text("utf-8"))) == (3, 4)
    assert upload_screenshots.main(["--manifest", str(manifest), "--dry-run"]) == 0
    assert "3 of 4 keys (75%)" in capsys.readouterr().out


def test_upload_attaches_each_screenshot_to_its_keys(manifest: Path) -> None:
    calls: list[tuple[str, str, Any]] = []
    shots = iter(
        [{"id": 1, "file_url": "https://t/s/1.png"}, {"id": 2, "file_url": "https://t/s/2.png"}]
    )
    unit_ids = {"sales.title": 11, "shell.save": 12, "auth.login.title": 13}

    def transport(method: str, url: str, **kwargs: Any) -> Any:
        calls.append((method, url, kwargs.get("data")))
        response = mock.Mock(status_code=200, content=b"{}", text="")
        if url.endswith("/screenshots/"):
            response.json.return_value = next(shots)
        elif "/units/" in url and method == "GET":
            key = url.split("context%3A%3D%22")[1].split("%22")[0]
            response.json.return_value = {"results": [{"id": unit_ids[key]}], "next": None}
        else:
            response.json.return_value = {}
        return response

    client = WeblateClient("https://t", "token", transport=transport)
    index = upload_screenshots.upload(
        json.loads(manifest.read_text("utf-8")), manifest.parent, client
    )
    assert index == {
        "sales.title": "https://t/s/1.png",
        "shell.save": "https://t/s/1.png",  # first screenshot that shows it
        "auth.login.title": "https://t/s/2.png",
    }
    attached = [
        (url, data) for method, url, data in calls if url.endswith("/units/") and method == "POST"
    ]
    assert attached == [
        ("https://t/api/screenshots/1/units/", {"unit_id": "11"}),
        ("https://t/api/screenshots/1/units/", {"unit_id": "12"}),
        ("https://t/api/screenshots/2/units/", {"unit_id": "13"}),
        ("https://t/api/screenshots/2/units/", {"unit_id": "12"}),
    ]


def test_upload_needs_the_tms(manifest: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NUMO9_TMS_URL", raising=False)
    assert upload_screenshots.main(["--manifest", str(manifest)]) == 2
