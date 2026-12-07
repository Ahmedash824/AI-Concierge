"""Retrieval evaluation against a tenant's `eval/golden.yaml` (recall@k / hit rate, MRR)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from app.rag.retriever import HybridRetriever
from app.rag.text import normalize_ar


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


@dataclass
class EvalResult:
    case: EvalCase
    rank: int | None  # 1-based rank of first matching chunk within k, else None
    top_sources: list[str] = field(default_factory=list)


@dataclass
class EvalReport:
    k: int
    results: list[EvalResult]

    def recall(self, lang: str | None = None) -> float:
        rs = [r for r in self.results if lang is None or r.case.lang == lang]
        return sum(r.rank is not None for r in rs) / len(rs) if rs else 0.0

    def mrr(self, lang: str | None = None) -> float:
        rs = [r for r in self.results if lang is None or r.case.lang == lang]
        return sum(1 / r.rank for r in rs if r.rank) / len(rs) if rs else 0.0

    def format(self) -> str:
        lines = []
        for r in self.results:
            mark = f"hit@{r.rank}" if r.rank else "MISS "
            lines.append(f"[{r.case.lang}] {mark:6} {r.case.q}" + ("" if r.rank else f"   <- top: {r.top_sources}"))
        lines.append("")
        for lang in sorted({r.case.lang for r in self.results}):
            n = sum(r.case.lang == lang for r in self.results)
            lines.append(f"recall@{self.k} {lang}: {self.recall(lang):.2f}  (n={n}, MRR {self.mrr(lang):.2f})")
        lines.append(f"recall@{self.k} all: {self.recall():.2f}  (n={len(self.results)}, MRR {self.mrr():.2f})")
        return "\n".join(lines)


def load_golden(path: Path) -> list[EvalCase]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [EvalCase(q=d["q"], lang=d.get("lang", "en"), expect=list(d["expect"])) for d in data]


def evaluate(retriever: HybridRetriever, cases: list[EvalCase], k: int = 5) -> EvalReport:
    results = []
    for case in cases:
        hits = retriever.search(case.q, top_k=k)
        expects = [normalize_for_match(e) for e in case.expect]
        rank = next(
            (
                i
                for i, h in enumerate(hits, start=1)
                if any(e in normalize_for_match(h.chunk.search_text) for e in expects)
            ),
            None,
        )
        results.append(EvalResult(case, rank, [f"{h.chunk.source}#{h.chunk.section or ''}"[:60] for h in hits[:3]]))
    return EvalReport(k=k, results=results)
