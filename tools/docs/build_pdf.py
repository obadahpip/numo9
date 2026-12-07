#!/usr/bin/env python3
"""Build the PDF set of the documentation from the built MkDocs site (T-04-T01, T-04-T16).

    mkdocs build --strict                       # site/ first
    python tools/docs/build_pdf.py              # every book of docs/pdf/books.yml -> site/pdf/
    python tools/docs/build_pdf.py --book api   # one book
    python tools/docs/build_pdf.py --check      # CI: every page of every book exists in docs/
                                                #     and in the mkdocs.yml nav (no PDF written)

A *book* is an ordered list of documentation pages (``docs/pdf/books.yml``). For each book the
script takes the rendered article of every page from ``site/`` (so the PDF shows exactly what the
site shows: admonitions, tables, code), drops the site chrome (navigation, header links, search),
adds a cover page with the version and a table of contents, and renders one PDF with WeasyPrint.
Links between pages become links to the published site when ``--site-url`` is given; images are
resolved from ``site/``.

The quick-reference cards of T-03-T14 are books too (``kind: quickref``): one or two pages, no
cover, a compact stylesheet. The page-count limit of a quick-reference card is checked after the
PDF is written.

Pure functions (``load_books``, ``page_html_path``, ``extract_article``, ``book_html``) carry the
logic and are unit-tested without WeasyPrint (``tools/docs/tests``).
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS_DIR = ROOT / "docs"
SITE_DIR = ROOT / "site"
BOOKS_FILE = DOCS_DIR / "pdf" / "books.yml"
MKDOCS_FILE = ROOT / "mkdocs.yml"
CSS_DIR = Path(__file__).resolve().parent

ARTICLE = re.compile(
    r"<article[^>]*class=\"[^\"]*md-content__inner[^\"]*\"[^>]*>(?P<body>.*?)</article>", re.S
)
HEADERLINK = re.compile(r"<a[^>]*class=\"headerlink\"[^>]*>.*?</a>", re.S)
EDIT_BUTTON = re.compile(r"<a[^>]*class=\"md-content__button[^\"]*\"[^>]*>.*?</a>", re.S)
ATTR_URL = re.compile(r"(?P<attr>\s(?:href|src))=\"(?P<url>[^\"]*)\"")
ABSOLUTE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|#|/)", re.I)


class BookError(ValueError):
    """The books file is invalid or names a page that doesn't exist."""


@dataclass(frozen=True)
class Book:
    id: str
    title: str
    pages: tuple[str, ...]
    kind: str = "guide"  # guide | quickref
    subtitle: str = ""
    max_pages: int | None = None
    audience: str = ""


@dataclass
class BuildResult:
    book: Book
    path: Path
    pages: int = 0
    problems: list[str] = field(default_factory=list)


def load_books(path: Path = BOOKS_FILE) -> list[Book]:
    """The books of ``books.yml``, validated (ids unique, kinds known, pages listed)."""
    import yaml

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    books: list[Book] = []
    seen: set[str] = set()
    for raw in data.get("books", []):
        book_id = str(raw.get("id", "")).strip()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", book_id):
            raise BookError(f"Book id {book_id!r} must be lower-case letters, digits and '-'.")
        if book_id in seen:
            raise BookError(f"Book id {book_id!r} is used twice.")
        seen.add(book_id)
        kind = str(raw.get("kind", "guide"))
        if kind not in ("guide", "quickref"):
            raise BookError(f"Book {book_id}: kind must be 'guide' or 'quickref', not {kind!r}.")
        pages = tuple(str(p) for p in raw.get("pages", []))
        if not pages:
            raise BookError(f"Book {book_id} lists no pages.")
        max_pages = raw.get("max_pages", 2 if kind == "quickref" else None)
        books.append(
            Book(
                id=book_id,
                title=str(raw.get("title", book_id)),
                subtitle=str(raw.get("subtitle", "")),
                pages=pages,
                kind=kind,
                max_pages=int(max_pages) if max_pages is not None else None,
                audience=str(raw.get("audience", "")),
            )
        )
    return books


def nav_pages(mkdocs_file: Path = MKDOCS_FILE) -> set[str]:
    """Every page path named in the ``nav`` of mkdocs.yml."""
    text = mkdocs_file.read_text(encoding="utf-8")
    return set(re.findall(r"([\w./-]+\.md)\s*$", text, re.M))


def check_books(
    books: list[Book], docs_dir: Path = DOCS_DIR, nav: set[str] | None = None
) -> list[str]:
    """Problems: a page missing from docs/ or (when ``nav`` is given) from the site's nav."""
    problems: list[str] = []
    for book in books:
        for page in book.pages:
            if not (docs_dir / page).is_file():
                problems.append(f"{book.id}: {page} does not exist in docs/")
            elif nav is not None and page not in nav:
                problems.append(f"{book.id}: {page} is not in the mkdocs.yml nav")
    return problems


def page_html_path(page: str, site_dir: Path = SITE_DIR) -> Path:
    """Where MkDocs (directory URLs) writes the page: ``a/b.md`` → ``site/a/b/index.html``."""
    stem = page[: -len(".md")] if page.endswith(".md") else page
    if stem == "index" or stem.endswith("/index"):
        return site_dir / stem[: -len("index")] / "index.html"
    return site_dir / stem / "index.html"


def page_url(page: str) -> str:
    """The page's directory URL relative to the site root (``a/b.md`` → ``a/b/``)."""
    stem = page[: -len(".md")]
    if stem == "index":
        return ""
    if stem.endswith("/index"):
        return stem[: -len("index")]
    return stem + "/"


def extract_article(document: str) -> str:
    """The rendered article of a site page, without header links and the edit button."""
    found = ARTICLE.search(document)
    if found is None:
        raise BookError("The page has no MkDocs Material article (was the site built?).")
    body = HEADERLINK.sub("", found.group("body"))
    return EDIT_BUTTON.sub("", body).strip()


def _rewrite_urls(body: str, page: str, site_dir: Path, site_url: str) -> str:
    """Relative links → the published site (or kept as anchors); relative images → files."""
    base = page_url(page)

    def resolve(match: re.Match[str]) -> str:
        attr, url = match.group("attr"), html.unescape(match.group("url"))
        if not url or ABSOLUTE.match(url):
            return match.group(0)
        target = os.path.normpath(os.path.join(base, url)).replace(os.sep, "/")
        if attr.strip() == "src":
            return f'{attr}="{(site_dir / target).resolve().as_uri()}"'
        if site_url:
            suffix = "/" if url.endswith("/") and not target.endswith("/") else ""
            return f'{attr}="{html.escape(site_url.rstrip("/") + "/" + target + suffix)}"'
        return f'{attr}="#"'

    return ATTR_URL.sub(resolve, body)


def _title_of(body: str, fallback: str) -> str:
    found = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
    if not found:
        return fallback
    return html.unescape(re.sub(r"<[^>]+>", "", found.group(1))).strip() or fallback


def book_html(
    book: Book,
    *,
    site_dir: Path = SITE_DIR,
    site_url: str = "",
    version: str = "",
    today: dt.date | None = None,
) -> str:
    """One HTML document for the whole book: cover, contents, then each page's article."""
    day = (today or dt.date.today()).isoformat()
    sections: list[str] = []
    contents: list[str] = []
    for n, page in enumerate(book.pages, start=1):
        source = page_html_path(page, site_dir)
        if not source.is_file():
            raise BookError(f"{book.id}: {source} is missing — run `mkdocs build` first.")
        article = extract_article(source.read_text(encoding="utf-8"))
        body = _rewrite_urls(article, page, site_dir, site_url)
        anchor = f"page-{n}"
        contents.append(f'<li><a href="#{anchor}">{html.escape(_title_of(body, page))}</a></li>')
        sections.append(f'<section class="page" id="{anchor}">{body}</section>')
    css_name = "quickref.css" if book.kind == "quickref" else "pdf.css"
    css = (CSS_DIR / css_name).read_text(encoding="utf-8")
    meta = " · ".join(x for x in (version and f"Version {version}", day) if x)
    head = (
        f'<!DOCTYPE html><html lang="en-CA"><head><meta charset="utf-8">'
        f"<title>{html.escape(book.title)}</title><style>{css}</style></head><body>"
    )
    if book.kind == "quickref":
        header = (
            f'<header class="qr-header"><span class="qr-brand">Numo9</span>'
            f'<h1 class="qr-title">{html.escape(book.title)}</h1>'
            f'<span class="qr-meta">{html.escape(meta)}</span></header>'
        )
        return head + header + "".join(sections) + "</body></html>"
    cover = (
        '<section class="cover"><p class="brand">Numo9</p>'
        f'<h1 class="cover-title">{html.escape(book.title)}</h1>'
        + (f'<p class="cover-subtitle">{html.escape(book.subtitle)}</p>' if book.subtitle else "")
        + f'<p class="cover-meta">{html.escape(meta)}</p></section>'
    )
    toc = '<section class="toc"><h2>Contents</h2><ol>' + "".join(contents) + "</ol></section>"
    return head + cover + toc + "".join(sections) + "</body></html>"


def render_pdf(document: str, output: Path, base_url: Path) -> int:
    """Write the PDF with WeasyPrint; the number of pages."""
    from weasyprint import HTML

    output.parent.mkdir(parents=True, exist_ok=True)
    rendered = HTML(string=document, base_url=str(base_url)).render()
    rendered.write_pdf(output)
    return len(rendered.pages)


def build(
    books: list[Book],
    *,
    site_dir: Path = SITE_DIR,
    out_dir: Path | None = None,
    site_url: str = "",
    version: str = "",
) -> list[BuildResult]:
    target = out_dir or site_dir / "pdf"
    results: list[BuildResult] = []
    for book in books:
        path = target / f"numo9-{book.id}.pdf"
        result = BuildResult(book, path)
        document = book_html(book, site_dir=site_dir, site_url=site_url, version=version)
        result.pages = render_pdf(document, path, site_dir)
        if book.max_pages is not None and result.pages > book.max_pages:
            result.problems.append(
                f"{book.id}: {result.pages} pages, the limit is {book.max_pages}"
            )
        results.append(result)
    return results


def write_manifest(results: list[BuildResult], directory: Path) -> Path:
    """``SHA256SUMS`` of the PDF set (``sha256sum -c`` format) for the acceptance package."""
    import hashlib

    lines = []
    for result in sorted(results, key=lambda r: r.path.name):
        digest = hashlib.sha256(result.path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {result.path.name}")
    manifest = directory / "SHA256SUMS"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--books", type=Path, default=BOOKS_FILE)
    parser.add_argument("--site", type=Path, default=SITE_DIR)
    parser.add_argument("--out", type=Path, default=None, help="default: <site>/pdf")
    parser.add_argument("--book", action="append", default=[], help="only this book id")
    parser.add_argument("--kind", choices=("guide", "quickref"), help="only books of this kind")
    parser.add_argument("--site-url", default=os.environ.get("DOCS_SITE_URL", ""))
    parser.add_argument("--version", default=os.environ.get("DOCS_VERSION", ""))
    parser.add_argument("--check", action="store_true", help="validate books.yml only")
    args = parser.parse_args(argv)

    try:
        books = load_books(args.books)
    except BookError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if args.book:
        unknown = sorted(set(args.book) - {b.id for b in books})
        if unknown:
            print(f"error: unknown book(s): {', '.join(unknown)}", file=sys.stderr)
            return 1
        books = [b for b in books if b.id in args.book]
    if args.kind:
        books = [b for b in books if b.kind == args.kind]
    problems = check_books(books, nav=nav_pages())
    if problems or args.check:
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        if not problems:
            print(f"{len(books)} books, {sum(len(b.pages) for b in books)} pages: OK")
        return 1 if problems else 0
    try:
        results = build(
            books,
            site_dir=args.site,
            out_dir=args.out,
            site_url=args.site_url,
            version=args.version,
        )
    except BookError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if results and not args.book and not args.kind:
        print(f"{write_manifest(results, results[0].path.parent)}: checksums of the PDF set")
    failed = False
    for result in results:
        print(f"{result.path}: {result.pages} pages")
        for problem in result.problems:
            failed = True
            print(f"error: {problem}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
