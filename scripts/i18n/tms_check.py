"""tms_check — validate the translation management system deployment (X-01-T02).

    python scripts/i18n/tms_check.py              # static checks of infra/tms
    python scripts/i18n/tms_check.py --compose    # + `docker compose config` with the template

Static checks (no Docker needed): every service image is pinned or overridable, Weblate requires
login and has registration closed, HTTPS is on, every secret comes from .env (no literal value),
the bot account variables are present, ports are only on the proxy, .env is git-ignored and the
template lists every variable the compose file needs. Exit code 1 on any problem.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
TMS_DIR = ROOT / "infra" / "tms"
COMPOSE = TMS_DIR / "docker-compose.tms.yml"
TEMPLATE = TMS_DIR / "tms.env.template"

SECRET_NAMES = re.compile(r"PASSWORD|TOKEN|SECRET|_KEY$")
VARIABLE = re.compile(r"\$\{([A-Z0-9_]+)(?::?[-?][^}]*)?\}")
REQUIRED_WEBLATE = {
    "WEBLATE_REQUIRE_LOGIN": "1",
    "WEBLATE_REGISTRATION_OPEN": "0",
    "WEBLATE_ENABLE_HTTPS": "1",
}
BOT_VARIABLES = ("WEBLATE_GITHUB_USERNAME", "WEBLATE_GITHUB_TOKEN")


def template_variables(path: Path = TEMPLATE) -> set[str]:
    names = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            names.add(line.split("=", 1)[0])
    return names


def check(compose_path: Path = COMPOSE, template_path: Path = TEMPLATE) -> list[str]:
    text = compose_path.read_text(encoding="utf-8")
    data: dict[str, Any] = yaml.safe_load(text)
    errors: list[str] = []
    services: dict[str, Any] = data.get("services", {})
    for name in ("database", "cache", "weblate", "caddy"):
        if name not in services:
            errors.append(f"service {name!r} missing")
    for name, service in services.items():
        image = str(service.get("image", ""))
        if not image or image.endswith(":latest") or (":" not in image and "${" not in image):
            errors.append(f"{name}: image {image!r} must be pinned (or set from .env)")
        if "ports" in service and name != "caddy":
            errors.append(f"{name}: only the proxy publishes ports")
        environment = service.get("environment", {}) or {}
        for key, value in environment.items():
            if SECRET_NAMES.search(key) and value and not str(value).startswith("${"):
                errors.append(f"{name}: {key} has a literal value — put it in .env")
    weblate = services.get("weblate", {}).get("environment", {}) or {}
    for key, wanted in REQUIRED_WEBLATE.items():
        if str(weblate.get(key)) != wanted:
            errors.append(f"weblate: {key} must be {wanted!r}")
    for key in BOT_VARIABLES:
        if key not in weblate:
            errors.append(f"weblate: bot account variable {key} missing")
    needed = set(VARIABLE.findall(text))
    missing = sorted(needed - template_variables(template_path))
    if missing:
        errors.append(f"{template_path.name}: missing {', '.join(missing)}")
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    if ".env" not in [line.strip() for line in gitignore]:
        errors.append(".gitignore must ignore .env")
    return errors


def compose_config(compose_path: Path = COMPOSE, template_path: Path = TEMPLATE) -> list[str]:
    """`docker compose config -q` with every template variable set to a dummy value."""
    docker = shutil.which("docker")
    if not docker:
        return ["docker not available — compose config not checked"]
    with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False) as env:
        for name in sorted(template_variables(template_path)):
            env.write(f"{name}=check-{name.lower()}\n")
    result = subprocess.run(  # noqa: S603  # fixed argument list, no user input
        [docker, "compose", "-f", str(compose_path), "--env-file", env.name, "config", "-q"],
        capture_output=True,
        text=True,
        check=False,
    )
    Path(env.name).unlink(missing_ok=True)
    return [] if result.returncode == 0 else [f"docker compose config: {result.stderr.strip()}"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--compose", action="store_true", help="also run docker compose config")
    args = parser.parse_args(argv)
    errors = check()
    if args.compose:
        errors += compose_config()
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        return 1
    print("tms_check: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
