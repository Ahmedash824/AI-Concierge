"""Paragraph/sentence-aware chunking with a small overlap."""

from __future__ import annotations

import hashlib
import re

from ingestion.normalize import detect_language
from models.db_schemas.chunk import Chunk, Section

_SENTENCE_END = re.compile(r"(?<=[.!?؟。])\s+|\n")


def _split_long(paragraph: str, size: int) -> list[str]:
    """Split a paragraph longer than `size` on sentence boundaries, then hard-wrap if still too long."""
    parts: list[str] = []
    buf = ""
    for sent in (s.strip() for s in _SENTENCE_END.split(paragraph)):
        if not sent:
            continue
        if buf and len(buf) + 1 + len(sent) > size:
            parts.append(buf)
            buf = ""
        while len(sent) > size:
            cut = sent.rfind(" ", 0, size)
            cut = cut if cut > size // 2 else size
            parts.append(sent[:cut].strip())
            sent = sent[cut:].strip()
        buf = f"{buf} {sent}".strip()
    if buf:
        parts.append(buf)
    return parts


def split_text(text: str, size: int = 900, overlap: int = 150) -> list[str]:
    pieces: list[str] = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if para:
            pieces.extend(_split_long(para, size) if len(para) > size else [para])

    chunks: list[str] = []
    current: list[str] = []
    for piece in pieces:
        length = sum(len(p) + 2 for p in current)
        if current and length + len(piece) > size:
            chunks.append("\n\n".join(current))
            # carry trailing pieces that fit in the overlap budget
            carry: list[str] = []
            for prev in reversed(current):
                if sum(len(c) for c in carry) + len(prev) > overlap:
                    break
                carry.insert(0, prev)
            current = carry
        current.append(piece)
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def chunk_id(source: str, index: int, text: str) -> str:
    digest = hashlib.sha1(f"{source}\x00{index}\x00{text}".encode()).hexdigest()[:12]
    return f"c_{digest}"


def chunk_sections(
    sections: list[Section], source: str, *, size: int = 900, overlap: int = 150, lang: str | None = None
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section in sections:
        for text in split_text(section.text, size, overlap):
            detected = lang or detect_language(f"{section.title or ''} {text}")
            chunks.append(
                Chunk(
                    id=chunk_id(source, len(chunks), text),
                    text=text,
                    source=source,
                    lang=detected,
                    section=section.title,
                    page=section.page,
                )
            )
    return chunks
