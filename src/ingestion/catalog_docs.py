"""Render catalog items as knowledge chunks so the assistant can answer about them."""

from __future__ import annotations

from ingestion.chunking import chunk_id
from models.db_schemas.chunk import Chunk
from models.db_schemas.tenant import Catalog, CatalogItem

CATALOG_SOURCE = "catalog.yaml"

_LABELS = {
    "en": {"price": "Price: from {p} {c}{u} (rates vary; staff will confirm)", "catalog": "Catalog"},
    "ar": {"price": "السعر: يبدأ من {p} {c}{u} (الأسعار متغيرة ويؤكدها فريق العمل)", "catalog": "الكتالوج"},
}


def _fmt_price(value: float) -> str:
    return f"{value:,.0f}" if value == int(value) else f"{value:,.2f}"


def item_text(item: CatalogItem, category: str, lang: str) -> str:
    labels = _LABELS[lang]
    lines = [f"{item.title.get(lang)} ({category})."]
    if item.description:
        lines.append(item.description.get(lang))
    if item.attributes:
        lines.append("; ".join(f"{k}: {v}" for k, v in item.attributes.items()))
    if item.price_from is not None:
        unit = f" {item.price_unit.get(lang)}" if item.price_unit else ""
        lines.append(labels["price"].format(p=_fmt_price(item.price_from), c=item.currency or "", u=unit))
    return "\n".join(lines)


def catalog_chunks(catalog: Catalog, languages: list[str]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for lang in [lang for lang in ("en", "ar") if lang in languages]:
        for item in catalog.items:
            cat = catalog.categories.get(item.category)
            category = cat.get(lang) if cat else item.category
            text = item_text(item, category, lang)
            chunks.append(
                Chunk(
                    id=chunk_id(CATALOG_SOURCE, len(chunks), text),
                    text=text,
                    source=CATALOG_SOURCE,
                    lang=lang,
                    section=f"{_LABELS[lang]['catalog']} > {category}",
                    metadata={"catalog_item": item.id},
                )
            )
    return chunks
