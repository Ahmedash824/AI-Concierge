"""Turn knowledge files into `Section`s. Supported: PDF, DOCX, MD, TXT, CSV and `*.urls` lists."""

from __future__ import annotations

import csv
import io
import logging
import re
import unicodedata
from html.parser import HTMLParser
from pathlib import Path

import httpx

from models.db_schemas.chunk import Section

log = logging.getLogger(__name__)

SUPPORTED_SUFFIXES = {".pdf", ".docx", ".md", ".markdown", ".txt", ".csv", ".urls"}
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


class LoaderError(Exception):
    pass


_LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"})
_AR_PRESENTATION = re.compile(r"[ﭐ-﷿ﹰ-﻿]+")


def clean_text(text: str) -> str:
    text = text.translate(_LIGATURES)
    # Arabic presentation forms (common in PDF extraction) -> standard letters
    text = _AR_PRESENTATION.sub(lambda m: unicodedata.normalize("NFKC", m.group(0)), text)
    text = text.replace(" ", " ").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # de-hyphenate PDF line breaks (Latin only)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return "\n".join(line.strip() for line in text.split("\n")).strip()


def _heading_sections(lines: list[tuple[int | None, str]], doc_title: str) -> list[Section]:
    """Group (level, text) lines into sections keyed by a heading breadcrumb.

    level is a heading level (1..6) or None for body text.
    """
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []
    body: list[str] = []

    def flush() -> None:
        text = clean_text("\n".join(body))
        if text:
            crumb = " > ".join([doc_title] + [h for _, h in stack]) if stack else doc_title
            sections.append(Section(text=text, title=crumb))
        body.clear()

    for level, text in lines:
        if level is None:
            body.append(text)
            continue
        flush()
        if level == 1 and not stack and not sections:
            doc_title = text.strip() or doc_title  # first H1 names the document
            continue
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, text.strip()))
    flush()
    return sections


def load_markdown(text: str, doc_title: str) -> list[Section]:
    lines: list[tuple[int | None, str]] = []
    for raw in text.splitlines():
        m = _MD_HEADING.match(raw.strip())
        lines.append((len(m.group(1)), m.group(2)) if m else (None, raw))
    return _heading_sections(lines, doc_title)


def load_pdf(path: Path) -> list[Section]:
    """Rebuild the heading structure from font sizes so sections flow across page breaks.

    Lines noticeably larger than the dominant body size become headings (bigger = higher level).
    Each section records the page it starts on.
    """
    from collections import Counter

    import pymupdf

    lines: list[tuple[float, str, int]] = []  # (font size, text, page)
    with pymupdf.open(path) as doc:
        title = (doc.metadata or {}).get("title") or path.stem
        for page_no, page in enumerate(doc, start=1):
            for block in page.get_text("dict", sort=True)["blocks"]:
                for line in block.get("lines", []):
                    spans = [s for s in line["spans"] if s["text"].strip()]
                    if spans:
                        text = "".join(s["text"] for s in line["spans"]).strip()
                        lines.append((round(max(s["size"] for s in spans), 1), text, page_no))
    if not lines:
        return []
    sizes = Counter()
    for size, text, _ in lines:
        sizes[size] += len(text)
    body = sizes.most_common(1)[0][0]
    heading_sizes = sorted({s for s, t, _ in lines if s >= body * 1.15}, reverse=True)
    level_of = {s: min(i + 1, 6) for i, s in enumerate(heading_sizes)}

    structured: list[tuple[int | None, str]] = []
    pages: list[int] = []
    for size, text, page in lines:
        is_heading = size in level_of and len(text) < 120
        structured.append((level_of[size] if is_heading else None, text))
        pages.append(page)
    sections = _heading_sections(structured, title)
    # attach start pages: walk sections in order and match their first body line
    cursor = 0
    for section in sections:
        first = section.text.split("\n", 1)[0]
        for i in range(cursor, len(structured)):
            line = clean_text(structured[i][1])
            if structured[i][0] is None and line and (first.startswith(line) or line.startswith(first)):
                section.page, cursor = pages[i], i + 1
                break
    return sections


def load_docx(path: Path) -> list[Section]:
    import docx

    document = docx.Document(str(path))
    title = document.core_properties.title or path.stem
    lines: list[tuple[int | None, str]] = []
    for para in document.paragraphs:
        style = (para.style.name or "").lower() if para.style is not None else ""
        m = re.match(r"heading (\d)", style)
        if style == "title":
            lines.append((1, para.text))
        elif m:
            lines.append((int(m.group(1)) + 1, para.text))
        elif para.text.strip():
            lines.append((None, para.text))
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            lines.append((None, " | ".join(c for c in cells if c)))
    return _heading_sections(lines, title)


def load_csv(text: str, doc_title: str) -> list[Section]:
    """One section per row: 'Column: value; ...' keeps each row self-describing for retrieval."""
    reader = csv.DictReader(io.StringIO(text))
    sections = []
    for row in reader:
        parts = [f"{k.strip()}: {v.strip()}" for k, v in row.items() if k and v and v.strip()]
        if parts:
            sections.append(Section(text="; ".join(parts), title=doc_title))
    return sections


class _HTMLText(HTMLParser):
    _SKIP = {"script", "style", "noscript", "nav", "footer", "header", "svg"}
    _BLOCK = {"p", "div", "li", "br", "tr", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[tuple[int | None, str]] = []
        self._buf: list[str] = []
        self._skip = 0
        self._heading: int | None = None
        self.title = ""
        self._in_title = False

    def _flush(self) -> None:
        text = " ".join("".join(self._buf).split())
        if text:
            self.lines.append((self._heading, text))
        self._buf = []

    def handle_starttag(self, tag, attrs):  # noqa: ANN001
        if tag in self._SKIP:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in self._BLOCK:
            self._flush()
            self._heading = int(tag[1]) if re.fullmatch(r"h[1-6]", tag) else None

    def handle_endtag(self, tag):  # noqa: ANN001
        if tag in self._SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._in_title = False
        elif tag in self._BLOCK:
            self._flush()
            self._heading = None

    def handle_data(self, data):  # noqa: ANN001
        if self._in_title:
            self.title += data
        elif not self._skip:
            self._buf.append(data)


def load_html(html: str, fallback_title: str) -> list[Section]:
    parser = _HTMLText()
    parser.feed(html)
    parser._flush()
    return _heading_sections(parser.lines, parser.title.strip() or fallback_title)


def fetch_url(url: str, timeout: float = 15.0) -> str:
    resp = httpx.get(url, timeout=timeout, follow_redirects=True, headers={"User-Agent": "ai-concierge-indexer"})
    resp.raise_for_status()
    return resp.text


def read_url_list(path: Path) -> list[str]:
    urls = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and re.match(r"^https?://", line):
            urls.append(line)
    return urls


def load_file(path: Path) -> list[Section]:
    """Load a local knowledge file (URL lists are handled by the indexer, one URL per source)."""
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            return load_pdf(path)
        if suffix == ".docx":
            return load_docx(path)
        text = path.read_text(encoding="utf-8-sig")
        if suffix in {".md", ".markdown"}:
            return load_markdown(text, path.stem)
        if suffix == ".csv":
            return load_csv(text, path.stem)
        if suffix == ".txt":
            text = clean_text(text)
            return [Section(text=text, title=path.stem)] if text else []
    except Exception as exc:
        raise LoaderError(f"could not read {path.name}: {exc}") from exc
    raise LoaderError(f"unsupported file type: {path.name}")
