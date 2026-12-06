"""The CRA XML schema bundle of a tax year (N-08-T02).

The CRA publishes one schema package per filing year for every information return filed over
Internet File Transfer (T619 transmittal, T4, T4A, T5 and their Summaries, among others):
``xmlschm1-<yy>-<n>.zip`` on the "Get ready to file" page. Slips of tax year *Y* are filed from
January of *Y + 1*, so tax year 2026 uses the **2027** package (``xmlschm1-27-1``, accepted from
11 January 2027). Schemas change every year, so each tax year has its own folder::

    numo9/yearend/xsd/<tax year>/manifest.json   — version manifest (always committed)
    numo9/yearend/xsd/<tax year>/README.md       — where the official package comes from
    numo9/yearend/xsd/<tax year>/*.xsd           — the official files, extracted from the package

The manifest names the package (file name, version, official URL, publication date, filing
window), the CRA specification pages, the return types it must cover and — once the package is
installed — every extracted file with its SHA-256 and the root schema(s). ``status`` is
``missing`` until ``manage.py yearend_xsd <tax year> --install <zip>`` extracts the official zip
(only ``.xsd`` files, no paths outside the folder), records the checksums and checks that the
schemas load. Numo9 never writes or edits a CRA schema: the files are the CRA's, byte for byte.

``load_schema(tax_year)`` gives the compiled schema for validation (N-08-T15) through
``xmlschema``; it raises ``SchemaBundleMissing`` — with the official URL to download — while the
package is not installed, a file is missing or changed, or ``xmlschema`` is not available.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from defusedxml import ElementTree

#: Where the bundles live (one folder per tax year).
XSD_ROOT = Path(__file__).resolve().parent / "xsd"
MANIFEST = "manifest.json"
XS = "{http://www.w3.org/2001/XMLSchema}"
#: The return types a bundle must cover for N-08 (the manifest's ``returns``).
RETURNS: tuple[str, ...] = ("T619", "T4", "T4 Summary", "T4A", "T4A Summary", "T5", "T5 Summary")
STATUS_MISSING = "missing"
STATUS_INSTALLED = "installed"
MAX_FILE_BYTES = 5 * 1024 * 1024
SAFE_NAME = re.compile(r"^[A-Za-z0-9_.\-]+\.xsd$")
SAFE_PART = re.compile(r"^[A-Za-z0-9_\-][A-Za-z0-9_.\-]*$")


class SchemaBundleMissing(RuntimeError):
    """The official schema bundle of a tax year can't be used (not installed, changed, or no
    ``xmlschema``). ``str()`` says what to do."""


class SchemaBundleRefused(ValueError):
    """An archive offered to ``install_bundle`` was refused (no schemas, unsafe names, too big)."""


@dataclass(frozen=True)
class BundleFile:
    name: str
    sha256: str
    size: int


@dataclass(frozen=True)
class Manifest:
    """The parsed ``manifest.json`` of a tax year."""

    tax_year: int
    status: str
    package: dict[str, Any]
    returns: tuple[str, ...]
    spec_pages: dict[str, str] = field(default_factory=dict)
    root: str = ""
    files: tuple[BundleFile, ...] = ()
    installed_at: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def installed(self) -> bool:
        return self.status == STATUS_INSTALLED

    @property
    def download_url(self) -> str:
        return str(self.package.get("url", ""))


def bundle_dir(tax_year: int, base: Path | None = None) -> Path:
    return (base or XSD_ROOT) / str(int(tax_year))


def tax_years(base: Path | None = None) -> list[int]:
    """Tax years with a manifest, oldest first."""
    root = base or XSD_ROOT
    return sorted(
        int(p.name)
        for p in root.iterdir()
        if p.is_dir() and p.name.isdigit() and (p / MANIFEST).is_file()
    )


def read_manifest(tax_year: int, base: Path | None = None) -> Manifest:
    path = bundle_dir(tax_year, base) / MANIFEST
    if not path.is_file():
        raise SchemaBundleMissing(
            f"There is no CRA schema manifest for tax year {tax_year} ({path})."
        )
    raw = json.loads(path.read_text(encoding="utf-8"))
    if int(raw.get("tax_year", 0)) != int(tax_year):
        raise SchemaBundleMissing(
            f"The manifest in {path} is for tax year {raw.get('tax_year')}, not {tax_year}."
        )
    return Manifest(
        tax_year=int(raw["tax_year"]),
        status=str(raw.get("status", STATUS_MISSING)),
        package=dict(raw.get("package", {})),
        returns=tuple(raw.get("returns", ())),
        spec_pages=dict(raw.get("spec_pages", {})),
        root=str(raw.get("root", "") or ""),
        files=tuple(
            BundleFile(str(f["name"]), str(f["sha256"]), int(f["size"]))
            for f in raw.get("files", [])
        ),
        installed_at=str(raw.get("installed_at", "") or ""),
        raw=raw,
    )


def _missing(manifest: Manifest, why: str) -> SchemaBundleMissing:
    package = manifest.package
    return SchemaBundleMissing(
        f"{why} Download the official CRA package {package.get('file', '?')} "
        f"(version {package.get('version', '?')}) from {manifest.download_url} and install it "
        f"with: manage.py yearend_xsd {manifest.tax_year} --install <path to the zip>."
    )


def verify(tax_year: int, base: Path | None = None) -> list[str]:
    """Problems with an installed bundle (missing / changed files, no root); empty when sound."""
    manifest = read_manifest(tax_year, base)
    if not manifest.installed:
        return [f"The CRA schema package for {tax_year} is not installed."]
    folder = bundle_dir(tax_year, base)
    problems: list[str] = []
    for item in manifest.files:
        path = folder / item.name
        if not path.is_file():
            problems.append(f"{item.name} is missing.")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != item.sha256:
            problems.append(f"{item.name} differs from the official file (SHA-256).")
    names = {f.name for f in manifest.files}
    if not manifest.root or manifest.root not in names:
        problems.append("The manifest names no root schema among its files.")
    return problems


def load_schema(tax_year: int, base: Path | None = None) -> Any:
    """The compiled schema of the tax year (``xmlschema.XMLSchema``) for validation."""
    manifest = read_manifest(tax_year, base)
    if not manifest.installed:
        raise _missing(manifest, f"The CRA XML schemas for tax year {tax_year} are not installed.")
    problems = verify(tax_year, base)
    if problems:
        raise _missing(manifest, " ".join(problems))
    try:
        import xmlschema
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise SchemaBundleMissing(
            "The xmlschema package is not installed (requirements/base.txt)."
        ) from error
    return xmlschema.XMLSchema(str(bundle_dir(tax_year, base) / manifest.root))


# ---- installing the official package ---------------------------------------------------------


def _references(content: bytes, name: str = "") -> set[str]:
    """Bundle paths a schema includes / imports / redefines (``schemaLocation`` resolved against
    the folder of the schema ``name``)."""
    tree = ElementTree.fromstring(content)
    folder = posixpath.dirname(name)
    found: set[str] = set()
    for tag in ("include", "import", "redefine", "override"):
        for node in tree.iter(f"{XS}{tag}"):
            location = node.get("schemaLocation")
            if location:
                found.add(posixpath.normpath(posixpath.join(folder, location.replace("\\", "/"))))
    return found


def roots_of(schemas: dict[str, bytes]) -> list[str]:
    """The schemas no other schema of the set includes or imports (sorted)."""
    referenced: set[str] = set()
    for name, content in schemas.items():
        referenced |= _references(content, name)
    return sorted(name for name in schemas if name not in referenced)


def _strip_common_folder(paths: list[PurePosixPath]) -> list[PurePosixPath]:
    """Drop the top folder every file of the archive sits in (``xmlschm1-27-1/…``)."""
    while paths and all(len(p.parts) > 1 for p in paths) and len({p.parts[0] for p in paths}) == 1:
        paths = [PurePosixPath(*p.parts[1:]) for p in paths]
    return paths


def install_bundle(
    tax_year: int,
    archive: bytes,
    *,
    base: Path | None = None,
    root: str = "",
    now: dt.datetime | None = None,
) -> Manifest:
    """Extract the ``.xsd`` files of an official CRA package into the tax year's folder and record
    them (name, SHA-256, size, root) in its manifest. Other files of the archive are ignored;
    names with a path outside the archive's folders, duplicates and oversized files are refused.
    ``root`` picks the root schema when the set has more than one."""
    manifest = read_manifest(tax_year, base)
    try:
        zipped = zipfile.ZipFile(io.BytesIO(archive))
    except zipfile.BadZipFile as error:
        raise SchemaBundleRefused("The file is not a zip archive.") from error
    found: list[tuple[PurePosixPath, Any]] = []
    for info in zipped.infolist():
        if info.is_dir():
            continue
        path = PurePosixPath(info.filename.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts:
            raise SchemaBundleRefused(f"Unsafe path in the archive: {info.filename}.")
        if path.suffix.lower() != ".xsd":
            continue
        if not SAFE_NAME.match(path.name) or not all(SAFE_PART.match(p) for p in path.parts[:-1]):
            raise SchemaBundleRefused(f"Unexpected schema file name: {info.filename}.")
        if info.file_size > MAX_FILE_BYTES:
            raise SchemaBundleRefused(f"{path.name} is larger than 5 MB.")
        found.append((path, info))
    schemas: dict[str, bytes] = {}
    # folders inside the package are kept: a schema includes another by its relative path
    for path, (_original, info) in zip(
        _strip_common_folder([p for p, _ in found]), found, strict=True
    ):
        name = path.as_posix()
        if name in schemas:
            raise SchemaBundleRefused(f"Two schemas are called {name} in the archive.")
        schemas[name] = zipped.read(info)
    if not schemas:
        raise SchemaBundleRefused("The archive holds no .xsd schema.")
    roots = roots_of(schemas)
    chosen = root or (roots[0] if len(roots) == 1 else "")
    if chosen not in schemas:
        raise SchemaBundleRefused(
            "Name the root schema with --root; candidates: " + ", ".join(roots or sorted(schemas))
        )
    folder = bundle_dir(tax_year, base)
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in schemas.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(content)
    raw = dict(manifest.raw)
    raw.update(
        status=STATUS_INSTALLED,
        root=chosen,
        root_candidates=roots,
        installed_at=(now or dt.datetime.now(dt.UTC)).replace(microsecond=0).isoformat(),
        archive_sha256=hashlib.sha256(archive).hexdigest(),
        files=[
            {"name": name, "sha256": hashlib.sha256(content).hexdigest(), "size": len(content)}
            for name, content in sorted(schemas.items())
        ],
    )
    (folder / MANIFEST).write_text(
        json.dumps(raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return read_manifest(tax_year, base)
