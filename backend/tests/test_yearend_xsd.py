"""N-08-T02 — the CRA XML schema bundle per tax year + version manifest.

Acceptance (XSDs load in xmlschema) needs the official package, which is not committed yet (see
numo9/yearend/xsd/2026/README.md): ``test_official_2026_bundle_loads`` is skipped until it is
installed. The rest checks the manifest and the install / verify / load path with a small
made-up schema set (not CRA schemas) in a temporary folder.
"""

from __future__ import annotations

import io
import json
import shutil
import zipfile
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from numo9.yearend import xsd

TYPES = b"""<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
  <xs:simpleType name="AmountType"><xs:restriction base="xs:decimal"/></xs:simpleType>
</xs:schema>
"""
ROOT = b"""<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
  <xs:include schemaLocation="sub/types.xsd"/>
  <xs:element name="Return"><xs:complexType><xs:sequence>
    <xs:element name="Amount" type="AmountType"/>
  </xs:sequence></xs:complexType></xs:element>
</xs:schema>
"""


def archive(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, content in files.items():
            z.writestr(name, content)
    return buffer.getvalue()


@pytest.fixture
def base(tmp_path: Path) -> Path:
    shutil.copytree(xsd.bundle_dir(2026), tmp_path / "2026")
    return tmp_path


def test_2026_manifest_names_the_official_package() -> None:
    manifest = xsd.read_manifest(2026)
    assert manifest.tax_year == 2026
    assert manifest.package["file"] == "xmlschm1-27-1.zip"
    assert manifest.package["version"] == "1-27-1"
    assert manifest.download_url == (
        "https://www.canada.ca/content/dam/cra-arc/serv-info/eservices/xmlschm1-27-1.zip"
    )
    assert set(manifest.returns) == set(xsd.RETURNS)
    assert all(url.startswith("https://www.canada.ca/") for url in manifest.spec_pages.values())
    assert {"T619", "T4", "T4A", "T5"} <= set(manifest.spec_pages)
    assert 2026 in xsd.tax_years()
    assert (xsd.bundle_dir(2026) / "README.md").is_file()


def test_missing_bundle_says_where_to_get_it() -> None:
    manifest = xsd.read_manifest(2026)
    if manifest.installed:
        pytest.skip("the official 2026 package is installed")
    with pytest.raises(xsd.SchemaBundleMissing) as error:
        xsd.load_schema(2026)
    message = str(error.value)
    assert "xmlschm1-27-1.zip" in message and manifest.download_url in message
    assert "yearend_xsd 2026 --install" in message
    assert xsd.verify(2026) == ["The CRA schema package for 2026 is not installed."]


def test_no_manifest_for_a_year(base: Path) -> None:
    with pytest.raises(xsd.SchemaBundleMissing):
        xsd.read_manifest(2031, base)


def test_install_records_files_checksums_and_root(base: Path) -> None:
    manifest = xsd.install_bundle(
        2026,
        archive({"pkg/root.xsd": ROOT, "pkg/sub/types.xsd": TYPES, "pkg/readme.txt": b"x"}),
        base=base,
    )
    assert manifest.installed and manifest.root == "root.xsd"
    # the package's top folder is dropped, its sub-folders are kept (includes are relative)
    assert [f.name for f in manifest.files] == ["root.xsd", "sub/types.xsd"]
    assert not (base / "2026" / "readme.txt").exists()
    assert (base / "2026" / "sub" / "types.xsd").read_bytes() == TYPES
    raw = json.loads((base / "2026" / "manifest.json").read_text())
    assert raw["package"]["file"] == "xmlschm1-27-1.zip"  # the package entry is kept
    assert raw["root_candidates"] == ["root.xsd"] and len(raw["archive_sha256"]) == 64
    assert xsd.verify(2026, base) == []
    (base / "2026" / "sub" / "types.xsd").write_bytes(TYPES.replace(b"decimal", b"string"))
    assert xsd.verify(2026, base) == ["sub/types.xsd differs from the official file (SHA-256)."]
    (base / "2026" / "sub" / "types.xsd").unlink()
    assert xsd.verify(2026, base) == ["sub/types.xsd is missing."]
    with pytest.raises(xsd.SchemaBundleMissing, match="sub/types.xsd is missing"):
        xsd.load_schema(2026, base)


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({"../evil.xsd": TYPES}, "Unsafe path"),
        ({"/abs/evil.xsd": TYPES}, "Unsafe path"),
        ({"a/x.xsd": TYPES, "b/x.xsd": TYPES}, "Name the root schema"),
        ({"bad dir/x.xsd": TYPES}, "Unexpected schema file name"),
        ({"notes.txt": b"x"}, "no .xsd"),
        ({"a.xsd": TYPES, "b.xsd": TYPES}, "Name the root schema"),
        ({"bad name.xsd": TYPES}, "Unexpected schema file name"),
    ],
)
def test_install_refusals(base: Path, files: dict[str, bytes], message: str) -> None:
    with pytest.raises(xsd.SchemaBundleRefused, match=message):
        xsd.install_bundle(2026, archive(files), base=base)
    assert xsd.read_manifest(2026, base).status == xsd.STATUS_MISSING


def test_install_refuses_the_same_path_twice(base: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z, pytest.warns(UserWarning):
        z.writestr("pkg/x.xsd", TYPES)
        z.writestr("pkg/x.xsd", TYPES)
    with pytest.raises(xsd.SchemaBundleRefused, match="Two schemas are called x.xsd"):
        xsd.install_bundle(2026, buffer.getvalue(), base=base)


def test_install_refuses_a_non_zip(base: Path) -> None:
    with pytest.raises(xsd.SchemaBundleRefused, match="not a zip"):
        xsd.install_bundle(2026, b"not a zip", base=base)


def test_root_can_be_named_among_several(base: Path) -> None:
    manifest = xsd.install_bundle(
        2026, archive({"a.xsd": TYPES, "b.xsd": TYPES}), base=base, root="b.xsd"
    )
    assert manifest.root == "b.xsd"


def test_installed_bundle_loads_in_xmlschema(base: Path) -> None:
    xmlschema = pytest.importorskip("xmlschema")
    xsd.install_bundle(2026, archive({"root.xsd": ROOT, "sub/types.xsd": TYPES}), base=base)
    schema = xsd.load_schema(2026, base)
    assert isinstance(schema, xmlschema.XMLSchema)
    assert schema.is_valid("<Return><Amount>12.50</Amount></Return>")
    assert not schema.is_valid("<Return><Amount>twelve</Amount></Return>")


def test_command_shows_the_package_and_check_fails_while_missing() -> None:
    out = io.StringIO()
    call_command("yearend_xsd", "2026", stdout=out)
    assert "xmlschm1-27-1.zip version 1-27-1" in out.getvalue()
    if not xsd.read_manifest(2026).installed:
        with pytest.raises(CommandError, match="not installed"):
            call_command("yearend_xsd", "2026", "--check", stdout=io.StringIO())


def test_official_2026_bundle_loads() -> None:
    """The acceptance of N-08-T02 — runs once the official package is installed."""
    if not xsd.read_manifest(2026).installed:
        pytest.skip("official CRA package xmlschm1-27-1.zip not installed yet (README.md)")
    pytest.importorskip("xmlschema")
    assert xsd.verify(2026) == []
    assert xsd.load_schema(2026) is not None
