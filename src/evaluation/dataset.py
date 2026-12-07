"""Golden question sets (`tenants/<id>/eval/golden.yaml`) and the text matching they use."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from ingestion.normalize import normalize_ar


def normalize_for_match(text: str) -> str:
    text = normalize_ar(text.lower())
    text = re.sub(r"[‐-―−]", "-", text)  # dashes
    text = re.sub(r"(?<=\d)[,٬](?=\d{3})", "", text)  # thousands separators
    text = text.replace("**", "")
    return re.sub(r"\s+", " ", text)


@dataclass
class EvalCase:
    q: str
    lang: str
    expect: list[str]


def load_golden(path: Path) -> list[EvalCase]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [EvalCase(q=d["q"], lang=d.get("lang", "en"), expect=list(d["expect"])) for d in data]
