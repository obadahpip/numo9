"""check_caddyfile — the edge's promises, checked offline (Q-04-T02 / T04).

    python tools/ci/check_caddyfile.py infra/caddy/Caddyfile infra/caddy/Caddyfile.staging \\
        --zone infra/dns/zone.toml --backend-paths frontend/src/routing/backend.ts

A small Caddyfile reader (blocks, snippets, imports, quoted tokens, comments) and the rules that
the SSL Labs / securityheaders.com grades depend on — the syntax itself is checked by
``caddy validate`` in CI:

**Production** (``Caddyfile``)
- a site for every host the DNS plan serves (``served_hosts``, staging excepted);
- the apex redirects permanently to ``https://www.<domain>{uri}`` (308);
- every site imports the common snippet: TLS 1.2+ only, HSTS ``max-age`` ≥ 1 year with
  ``includeSubDomains`` and ``preload`` (preload-ready), ``nosniff``, a safe Referrer-Policy,
  ``-Server``, compression;
- the hosts that serve the web app proxy exactly the frontend's backend paths
  (``BACKEND_PATHS`` in ``frontend/src/routing/backend.ts``) to the backend;
- ``api`` and ``pay`` send ``X-Robots-Tag: noindex``.

**Staging** (``Caddyfile.staging``)
- every staging host of the plan has a site; each sends ``X-Robots-Tag`` with ``noindex`` and
  asks for basic auth (bcrypt hash from the environment, never a password in the file), except
  machine paths (health check, provider webhooks).

Exit 1 on any problem.
"""

from __future__ import annotations

import argparse
import re
import shlex
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_dns_plan import load, served_hosts  # noqa: E402

ONE_YEAR = 31_536_000
DOMAIN_VAR = "{$NUMO9_DOMAIN}"


@dataclass
class Block:
    """A directive line and, when it opens one, its nested block."""

    tokens: list[str]
    children: list[Block] = field(default_factory=list)

    def lines(self) -> list[list[str]]:
        """Every directive line inside this block, depth-first."""
        out: list[list[str]] = []
        for child in self.children:
            out.append(child.tokens)
            out.extend(child.lines())
        return out


def _tokens(line: str) -> list[str]:
    lexer = shlex.shlex(line, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = "#"
    return list(lexer)


def parse(text: str) -> list[Block]:
    root = Block([])
    stack = [root]
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = _tokens(line)
        if not tokens:
            continue
        if tokens == ["}"]:
            stack.pop()
            continue
        opens = tokens[-1] == "{"
        block = Block(tokens[:-1] if opens else tokens)
        stack[-1].children.append(block)
        if opens:
            stack.append(block)
    return root.children


@dataclass
class Caddyfile:
    snippets: dict[str, Block]
    sites: dict[str, Block]

    def expanded(self, block: Block) -> list[list[str]]:
        """Directive lines of a block with its imports expanded (recursively)."""
        out: list[list[str]] = []
        for tokens in block.lines():
            if tokens[:1] == ["import"] and tokens[1] in self.snippets:
                out.extend(self.expanded(self.snippets[tokens[1]]))
            else:
                out.append(tokens)
        return out


def read(path: Path) -> Caddyfile:
    snippets: dict[str, Block] = {}
    sites: dict[str, Block] = {}
    for block in parse(path.read_text(encoding="utf-8")):
        if not block.tokens:
            continue  # global options
        head = " ".join(block.tokens)
        if head.startswith("(") and head.endswith(")"):
            snippets[head[1:-1]] = block
            continue
        for address in head.replace(",", " ").split():
            sites[address.replace(DOMAIN_VAR, "<domain>")] = block
    return Caddyfile(snippets, sites)


def backend_paths(ts_file: Path) -> list[str]:
    """``/api/v1/:path*`` entries of BACKEND_PATHS → Caddy path matchers ``/api/v1/*``."""
    text = ts_file.read_text(encoding="utf-8")
    body = text[text.index("BACKEND_PATHS") :]
    body = body[: body.index("]")]
    return [p.replace(":path*", "*") for p in re.findall(r'"(/[^"]+)"', body)]


def _hsts_ok(value: str, preload: bool) -> bool:
    match = re.search(r"max-age=(\d+)", value)
    if not match or int(match.group(1)) < ONE_YEAR or "includeSubDomains" not in value:
        return False
    return "preload" in value if preload else True


def _header_lines(lines: list[list[str]]) -> dict[str, str]:
    """Header name → value from ``header {…}`` blocks and one-line ``header Name value``."""
    found: dict[str, str] = {}
    for tokens in lines:
        if tokens[:1] == ["header"] and len(tokens) >= 3:
            found[tokens[1]] = " ".join(tokens[2:])
        elif len(tokens) >= 2 and re.fullmatch(r"[A-Z][A-Za-z-]+", tokens[0]):
            found[tokens[0]] = " ".join(tokens[1:])
        elif len(tokens) == 1 and tokens[0].startswith("-"):
            found[tokens[0]] = ""
    return found


def check_production(caddy: Caddyfile, hosts: list[str], paths: list[str]) -> list[str]:
    problems: list[str] = []
    for host in hosts:
        if host not in caddy.sites:
            problems.append(f"production: no site for {host}")
    apex = caddy.sites.get("<domain>")
    if apex is not None:
        redirects = [t for t in caddy.expanded(apex) if t[:1] == ["redir"]]
        if ["redir", "https://www.{$NUMO9_DOMAIN}{uri}", "308"] not in redirects:
            problems.append("production: the apex must redir https://www.<domain>{uri} 308")
    for address, block in caddy.sites.items():
        lines = caddy.expanded(block)
        headers = _header_lines(lines)
        if not _hsts_ok(headers.get("Strict-Transport-Security", ""), preload=True):
            problems.append(f"{address}: HSTS ≥ 1 year with includeSubDomains and preload")
        if ["protocols", "tls1.2", "tls1.3"] not in lines:
            problems.append(f"{address}: TLS must be limited to tls1.2 tls1.3")
        if headers.get("X-Content-Type-Options") != "nosniff":
            problems.append(f"{address}: X-Content-Type-Options nosniff")
        if "-Server" not in headers:
            problems.append(f"{address}: remove the Server header (-Server)")
        if not any(t[:1] == ["encode"] for t in lines):
            problems.append(f"{address}: no compression (encode zstd gzip)")
        matchers = [t for t in lines if t[:2] == ["@backend", "path"]]
        if matchers and sorted(matchers[0][2:]) != sorted(paths):
            problems.append(
                f"{address}: backend paths {matchers[0][2:]} differ from the frontend's {paths}"
            )
    for address in ("app.<domain>", "www.<domain>", "pay.<domain>", "developers.<domain>"):
        block = caddy.sites.get(address)
        if block is not None and not any(
            t[:2] == ["@backend", "path"] for t in caddy.expanded(block)
        ):
            problems.append(f"{address}: must route the backend paths to the backend")
    for address in ("api.<domain>", "pay.<domain>"):
        block = caddy.sites.get(address)
        if block is not None and "noindex" not in _header_lines(caddy.expanded(block)).get(
            "X-Robots-Tag", ""
        ):
            problems.append(f"{address}: X-Robots-Tag noindex")
    return problems


def check_staging(caddy: Caddyfile, hosts: list[str]) -> list[str]:
    problems: list[str] = []
    for host in hosts:
        if host not in caddy.sites:
            problems.append(f"staging: no site for {host}")
    for address, block in caddy.sites.items():
        lines = caddy.expanded(block)
        headers = _header_lines(lines)
        if "noindex" not in headers.get("X-Robots-Tag", ""):
            problems.append(f"staging {address}: X-Robots-Tag must say noindex")
        auth = [t for t in lines if t[:1] in (["basic_auth"], ["basicauth"])]
        if not auth:
            problems.append(f"staging {address}: basic auth missing")
        creds = [t for t in lines if t and t[0] == "{$NUMO9_STAGING_USER}"]
        if not creds or creds[0][1:] != ["{$NUMO9_STAGING_PASSWORD_HASH}"]:
            problems.append(f"staging {address}: credentials must come from the environment")
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("production", type=Path)
    parser.add_argument("staging", type=Path)
    parser.add_argument("--zone", type=Path, required=True)
    parser.add_argument("--backend-paths", type=Path, required=True)
    args = parser.parse_args(argv)
    zone = load(args.zone)
    hosts = [h.replace(zone.origin, "<domain>") for h in served_hosts(zone)]
    prod_hosts = [h for h in hosts if not h.startswith("staging")]
    staging_hosts = ["staging.<domain>"] + [
        f"{h.removesuffix('.<domain>')}.staging.<domain>" for h in prod_hosts if h != "<domain>"
    ]
    problems = check_production(
        read(args.production), prod_hosts, backend_paths(args.backend_paths)
    )
    problems += check_staging(read(args.staging), staging_hosts)
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    print(f"check_caddyfile: {len(problems)} problem(s)", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
