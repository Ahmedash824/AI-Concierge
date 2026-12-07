"""Language detection, Arabic normalisation and BM25 tokenisation.

Ported from the reference banking RAG project (normalize_ar / stem_ar / is_arabic) and extended with
stop-words for Modern Standard and Egyptian/Gulf Arabic plus a tiny English suffix stripper.
Normalisation is only used for matching; original text is always kept for display.
"""

from __future__ import annotations

import re
from typing import Literal

Lang = Literal["ar", "en", "other"]

_AR_CHARS = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿ]")
_LATIN = re.compile(r"[A-Za-z]")
_LETTER = re.compile(r"[^\W\d_]", re.UNICODE)
_AR_DIAC = re.compile(r"[ً-ٰٟـ]")  # harakat, superscript alef, tatweel
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_AR_PREFIXES = ("وبال", "وال", "بال", "كال", "فال", "لل", "ال")
_TOKEN = re.compile(r"\w+", re.UNICODE)

AR_STOPWORDS = frozenset(
    """
    في من علي الي عن مع هل ما ماذا متي اين كيف كم هو هي هذا هذه ذلك تلك التي الذي او ثم ان لا لم لن قد
    كل اي عند لدي لديكم عندكم يوجد هناك انا نحن انت انتم لكم لي به بها فيه فيها منه منها و ب ل يا اريد
    ممكن مافي ايه امتي فين ازاي كام عايز عاوز عايزه ده دي دا بتاع بتاعه بتاعت لو سمحت حضرتك شو وين ليش
    ابغي ابي ودي بكم عندكو
    """.split()
)
EN_STOPWORDS = frozenset(
    """
    a an the and or but if of to in on at for from by with about as is are was were be been being do
    does did have has had i you he she it we they me my your our their this that these those what which
    who whom when where why how can could would should will shall may might must there here any some
    please tell know want like get much many also just than then so not no yes hi hello
    """.split()
)


def detect_language(text: str) -> Lang:
    """Classify text as Arabic, English, or other (any other script / Latin language with few English words)."""
    ar = len(_AR_CHARS.findall(text))
    lat = len(_LATIN.findall(text))
    letters = len(_LETTER.findall(text))
    if letters == 0:
        return "en"
    if ar and ar / letters > 0.3:
        return "ar"
    if lat / letters > 0.6:
        words = [w.lower() for w in _TOKEN.findall(text)]
        # Latin-script but not English (French, Franco-Arabic, ...) -> other, unless obviously English.
        if not words or any(w in EN_STOPWORDS for w in words) or len(words) <= 3:
            return "en"
        return "other"
    return "other"


def normalize_ar(text: str) -> str:
    text = text.translate(_AR_DIGITS)
    text = _AR_DIAC.sub("", text)
    text = re.sub("[إأآٱ]", "ا", text)
    return text.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")


def _stem_ar(tok: str) -> str:
    for p in _AR_PREFIXES:
        if tok.startswith(p) and len(tok) - len(p) >= 2:
            return tok[len(p) :]
    return tok


def _stem_en(tok: str) -> str:
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith(("ss", "us", "is")):
        return tok[:-1]
    return tok


def tokenize(text: str) -> list[str]:
    """Tokens for BM25: normalised, stop-words removed, light prefix/suffix stemming."""
    out: list[str] = []
    for tok in _TOKEN.findall(normalize_ar(text.lower())):
        if _AR_CHARS.match(tok):
            if tok in AR_STOPWORDS:
                continue
            tok = _stem_ar(tok)
            if tok in AR_STOPWORDS or len(tok) < 2:
                continue
        else:
            if tok in EN_STOPWORDS:
                continue
            tok = _stem_en(tok)
        out.append(tok)
    return out
