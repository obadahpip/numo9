"""Tests for the Caddyfile checks (Q-04-T02 / T04) — and the Numo9 Caddyfiles themselves."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

from check_caddyfile import (  # noqa: E402
    backend_paths,
    check_production,
    check_staging,
    main,
    parse,
    read,
)

ROOT = Path(__file__).resolve().parents[2]
PROD = ROOT / "infra" / "caddy" / "Caddyfile"
STAGING = ROOT / "infra" / "caddy" / "Caddyfile.staging"
ZONE = ROOT / "infra" / "dns" / "zone.toml"
BACKEND_TS = ROOT / "frontend" / "src" / "routing" / "backend.ts"
PATHS = ["/api/v1/*", "/_allauth/*", "/api/public/*", "/oauth/*"]


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "Caddyfile"
    path.write_text(text, encoding="utf-8")
    return path


GOOD = """
{
	email {$NUMO9_ACME_EMAIL}
}
(common) {
	tls {
		protocols tls1.2 tls1.3
	}
	header {
		Strict-Transport-Security "max-age=63072000; includeSubDomains; preload"
		X-Content-Type-Options "nosniff"
		-Server
	}
	encode zstd gzip
}
{$NUMO9_DOMAIN} {
	import common
	redir https://www.{$NUMO9_DOMAIN}{uri} 308
}
www.{$NUMO9_DOMAIN} {
	import common
	@backend path /api/v1/* /_allauth/* /api/public/* /oauth/*
	handle @backend {
		reverse_proxy backend:8000
	}
}
"""


def test_the_numo9_caddyfiles_pass() -> None:
    assert backend_paths(BACKEND_TS) == PATHS
    args = [str(PROD), str(STAGING), "--zone", str(ZONE), "--backend-paths", str(BACKEND_TS)]
    assert main(args) == 0


def test_parser_reads_blocks_quotes_and_comments() -> None:
    blocks = parse('a {\n\tb "c d" # note\n\te {\n\t\tf\n\t}\n}\n# x\n')
    assert blocks[0].tokens == ["a"]
    assert blocks[0].lines() == [["b", "c d"], ["e"], ["f"]]


def test_a_good_minimal_production_file(tmp_path: Path) -> None:
    caddy = read(write(tmp_path, GOOD))
    assert check_production(caddy, ["<domain>", "www.<domain>"], PATHS) == []


def test_missing_site_redirect_hsts_and_tls(tmp_path: Path) -> None:
    text = (
        GOOD.replace(" 308", " 302")
        .replace("; preload", "")
        .replace("protocols tls1.2 tls1.3", "protocols tls1.0 tls1.3")
    )
    found = check_production(read(write(tmp_path, text)), ["<domain>", "app.<domain>"], PATHS)
    assert "production: no site for app.<domain>" in found
    assert any("redir" in p for p in found)
    assert any("HSTS" in p for p in found)
    assert any("tls1.2 tls1.3" in p for p in found)


def test_backend_paths_must_match_the_frontend(tmp_path: Path) -> None:
    text = GOOD.replace(" /oauth/*", "")
    found = check_production(read(write(tmp_path, text)), [], PATHS)
    assert any("backend paths" in p for p in found)


def test_staging_needs_noindex_and_env_basic_auth(tmp_path: Path) -> None:
    text = """
staging.{$NUMO9_DOMAIN} {
	header X-Robots-Tag "noindex"
	basic_auth {
		admin $2a$14$hardcodedhash
	}
}
"""
    found = check_staging(read(write(tmp_path, text)), ["staging.<domain>", "www.staging.<domain>"])
    assert "staging: no site for www.staging.<domain>" in found
    assert any("credentials must come from the environment" in p for p in found)
    found = check_staging(read(write(tmp_path, "staging.{$NUMO9_DOMAIN} {\n}\n")), [])
    assert any("noindex" in p for p in found) and any("basic auth" in p for p in found)
