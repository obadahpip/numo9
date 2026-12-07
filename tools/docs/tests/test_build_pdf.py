"""Tests for the documentation PDF builder (T-04-T01)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from build_pdf import (
    Book,
    BookError,
    book_html,
    check_books,
    extract_article,
    load_books,
    main,
    nav_pages,
    page_html_path,
)

ROOT = Path(__file__).resolve().parents[3]

ARTICLE = """<html><body><nav>site nav</nav>
<article class="md-content__inner md-typeset">
<a href="https://github.com/x/edit/a.md" title="Edit" class="md-content__button md-icon">E</a>
<h1 id="first">First page<a class="headerlink" href="#first" title="Permanent link">&para;</a></h1>
<p>See <a href="../b/">page B</a>, <a href="#first">this</a> and
<a href="https://example.org/x">outside</a>.</p>
<img src="../img/logo.png" alt="logo">
</article></body></html>"""


def site(tmp_path: Path) -> Path:
    root = tmp_path / "site"
    for page in ("a", "b"):
        (root / page).mkdir(parents=True)
        (root / page / "index.html").write_text(
            ARTICLE.replace("First page", f"Page {page.upper()}"), encoding="utf-8"
        )
    (root / "index.html").write_text(ARTICLE, encoding="utf-8")
    return root


def test_page_paths_follow_directory_urls(tmp_path: Path) -> None:
    assert page_html_path("a/b.md", tmp_path) == tmp_path / "a" / "b" / "index.html"
    assert page_html_path("index.md", tmp_path) == tmp_path / "index.html"
    assert page_html_path("adr/index.md", tmp_path) == tmp_path / "adr" / "index.html"


def test_extract_article_drops_site_chrome() -> None:
    body = extract_article(ARTICLE)
    assert "site nav" not in body
    assert "headerlink" not in body and "&para;" not in body
    assert "md-content__button" not in body
    assert body.startswith('<h1 id="first">First page</h1>')
    with pytest.raises(BookError):
        extract_article("<html><body><p>no article</p></body></html>")


def test_book_html_has_cover_contents_and_rewritten_links(tmp_path: Path) -> None:
    root = site(tmp_path)
    book = Book(id="demo", title="Demo guide", subtitle="Sub", pages=("a.md", "b.md"))
    document = book_html(
        book,
        site_dir=root,
        site_url="https://docs.example.test",
        version="1.0.0",
        today=dt.date(2026, 12, 7),
    )
    assert '<h1 class="cover-title">Demo guide</h1>' in document
    assert "Version 1.0.0 · 2026-12-07" in document
    assert '<li><a href="#page-1">Page A</a></li><li><a href="#page-2">Page B</a></li>' in document
    assert 'href="https://docs.example.test/b/"' in document  # relative link → site
    assert 'href="#first"' in document and 'href="https://example.org/x"' in document
    assert f'src="{(root / "img" / "logo.png").resolve().as_uri()}"' in document
    assert document.index("Page A") < document.index('id="page-2"')


def test_quickref_has_no_cover(tmp_path: Path) -> None:
    root = site(tmp_path)
    book = Book(id="qr", title="Card", pages=("a.md",), kind="quickref", max_pages=2)
    document = book_html(book, site_dir=root)
    assert "cover-title" not in document and 'class="qr-title">Card<' in document
    assert 'href="#"' in document  # no site URL: cross-page links are neutralised


def test_missing_built_page_is_reported(tmp_path: Path) -> None:
    with pytest.raises(BookError, match="run `mkdocs build` first"):
        book_html(Book(id="x", title="X", pages=("nope.md",)), site_dir=tmp_path)


def test_load_books_validates(tmp_path: Path) -> None:
    path = tmp_path / "books.yml"
    path.write_text(
        "books:\n  - id: one\n    title: One\n    pages: [a.md]\n"
        "  - id: card\n    kind: quickref\n    pages: [b.md]\n",
        encoding="utf-8",
    )
    one, card = load_books(path)
    assert (one.kind, one.max_pages) == ("guide", None)
    assert (card.kind, card.max_pages, card.title) == ("quickref", 2, "card")
    for bad, message in (
        ("books:\n  - id: Bad Id\n    pages: [a.md]\n", "lower-case"),
        ("books:\n  - id: a\n    pages: [a.md]\n  - id: a\n    pages: [a.md]\n", "twice"),
        ("books:\n  - id: a\n    pages: []\n", "no pages"),
        ("books:\n  - id: a\n    kind: poster\n    pages: [a.md]\n", "kind"),
    ):
        path.write_text(bad, encoding="utf-8")
        with pytest.raises(BookError, match=message):
            load_books(path)


def test_check_books_finds_missing_and_unlisted_pages(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("# A\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# B\n", encoding="utf-8")
    book = Book(id="x", title="X", pages=("a.md", "b.md", "c.md"))
    assert check_books([book], tmp_path, nav={"a.md"}) == [
        "x: b.md is not in the mkdocs.yml nav",
        "x: c.md does not exist in docs/",
    ]


def test_repository_books_are_valid() -> None:
    books = load_books(ROOT / "docs" / "pdf" / "books.yml")
    assert books, "docs/pdf/books.yml lists no books"
    assert check_books(books, ROOT / "docs", nav=nav_pages(ROOT / "mkdocs.yml")) == []
    assert main(["--check"]) == 0


def test_render_pdf_writes_a_pdf(tmp_path: Path) -> None:
    pytest.importorskip("weasyprint")
    root = site(tmp_path)
    books = tmp_path / "books.yml"
    books.write_text(
        "books:\n  - id: demo\n    title: Demo\n    pages: [a.md, b.md]\n"
        "  - id: card\n    kind: quickref\n    title: Card\n    pages: [a.md]\n",
        encoding="utf-8",
    )
    out = tmp_path / "pdf"
    # --check validates against the repository nav, so build through the API instead.
    from build_pdf import build

    results = build(load_books(books), site_dir=root, out_dir=out, version="t")
    assert [r.path.name for r in results] == ["numo9-demo.pdf", "numo9-card.pdf"]
    assert all(r.path.read_bytes().startswith(b"%PDF") for r in results)
    assert results[0].pages >= 3  # cover, contents, pages
    assert results[1].pages == 1 and results[1].problems == []


def test_manifest_lists_every_pdf_with_its_sha256(tmp_path: Path) -> None:
    import hashlib

    from build_pdf import BuildResult, write_manifest

    files = []
    for name in ("numo9-b.pdf", "numo9-a.pdf"):
        path = tmp_path / name
        path.write_bytes(name.encode())
        files.append(BuildResult(Book(id=name, title=name, pages=("x.md",)), path, pages=1))
    manifest = write_manifest(files, tmp_path)
    assert manifest.read_text(encoding="utf-8").splitlines() == [
        f"{hashlib.sha256(b'numo9-a.pdf').hexdigest()}  numo9-a.pdf",
        f"{hashlib.sha256(b'numo9-b.pdf').hexdigest()}  numo9-b.pdf",
    ]


def test_every_role_has_a_quick_reference_card_of_at_most_two_pages() -> None:
    cards = [b for b in load_books(ROOT / "docs" / "pdf" / "books.yml") if b.kind == "quickref"]
    assert {b.id.removeprefix("quickref-") for b in cards} == {
        "platform-owner",
        "practice-admin",
        "accountant",
        "payroll-specialist",
        "org-owner",
        "org-user",
        "employee",
    }
    assert all(b.max_pages == 2 and len(b.pages) == 1 for b in cards)
    assert all(b.pages[0].startswith("training/quickref/") for b in cards)


def test_a_card_over_its_page_limit_is_reported(tmp_path: Path) -> None:
    pytest.importorskip("weasyprint")
    from build_pdf import build

    root = site(tmp_path)
    long_page = root / "long"
    long_page.mkdir()
    filler = "".join(f"<p>Line {n} of a long card.</p>" for n in range(400))
    (long_page / "index.html").write_text(
        ARTICLE.replace("<h1", filler + "<h1", 1), encoding="utf-8"
    )
    card = Book(id="long", title="Long", pages=("long.md",), kind="quickref", max_pages=2)
    [result] = build([card], site_dir=root, out_dir=tmp_path / "out")
    assert result.pages > 2 and result.problems == [f"long: {result.pages} pages, the limit is 2"]
