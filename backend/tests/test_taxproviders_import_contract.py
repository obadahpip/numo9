"""P-06-T17 — import-linter contract: ``numo9.taxpayments`` imports only
``numo9.taxproviders.interface``. Acceptance: CI (``lint-imports``) fails on a direct adapter
import — proven by planting one and running the real command."""

from __future__ import annotations

import ast
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
PACKAGE = BACKEND / "numo9" / "taxpayments"
PROVIDERS = BACKEND / "numo9" / "taxproviders"
NAME = "Tax payments import only numo9.taxproviders.interface (P-06-T17)"


def lint_imports() -> subprocess.CompletedProcess[str]:
    command = shutil.which("lint-imports") or str(Path(sys.executable).with_name("lint-imports"))
    return subprocess.run(  # noqa: S603 - fixed command
        [command, "--no-cache"],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        check=False,
    )


def test_contract_forbids_every_provider_module_but_the_interface() -> None:
    config = tomllib.loads((BACKEND / "pyproject.toml").read_text(encoding="utf-8"))
    [contract] = [c for c in config["tool"]["importlinter"]["contracts"] if c["name"] == NAME]
    assert contract["source_modules"] == ["numo9.taxpayments"]
    modules = {
        f"numo9.taxproviders.{p.stem}"
        for p in PROVIDERS.iterdir()
        if (p.suffix == ".py" and p.stem not in ("__init__", "apps", "interface", "permissions"))
        or (
            p.is_dir()
            and (p / "__init__.py").exists()
            and p.name not in ("migrations", "management")
        )
    }
    assert modules - set(contract["forbidden_modules"]) == set()
    assert "numo9.taxproviders.interface" not in contract["forbidden_modules"]


def test_taxpayments_source_imports_only_the_interface() -> None:
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = (
                [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else []
            )
            for name in names:
                if name.startswith("numo9.taxproviders"):
                    assert name in ("numo9.taxproviders", "numo9.taxproviders.interface"), (
                        f"{path.name} imports {name}"
                    )


def test_lint_imports_fails_on_a_direct_adapter_import() -> None:
    assert lint_imports().returncode == 0
    planted = PACKAGE / "_contract_probe.py"
    planted.write_text(
        "from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider\n"
        "__all__ = ['StubTaxPaymentProvider']\n",
        encoding="utf-8",
    )
    try:
        broken = lint_imports()
    finally:
        planted.unlink()
    assert broken.returncode != 0
    assert "BROKEN" in broken.stdout and "numo9.taxproviders.adapters" in broken.stdout
