from pathlib import Path

import pytest

from ingestion.extraction import LoaderError, load_csv, load_file, load_html, load_markdown

KNOWLEDGE = Path(__file__).resolve().parents[2] / "tenants" / "hotel-demo" / "knowledge"


def test_markdown_breadcrumbs():
    md = "# Guide\n\nIntro.\n\n## Pools\n\n### Lagoon\nOpen 8-6.\n\n## Spa\nOpen 10-10."
    secs = load_markdown(md, "fallback")
    assert [s.title for s in secs] == ["Guide", "Guide > Pools > Lagoon", "Guide > Spa"]
    assert secs[1].text == "Open 8-6."


def test_csv_rows_are_self_describing():
    secs = load_csv("Name,Price\nSwedish,1600\nHammam,\n", "spa")
    assert secs[0].text == "Name: Swedish; Price: 1600"
    assert secs[1].text == "Name: Hammam"


def test_html_strips_scripts_and_keeps_headings():
    html = "<html><title>Menu</title><script>x()</script><h1>Menu</h1><h2>Drinks</h2><p>Tea 50</p></html>"
    secs = load_html(html, "u")
    assert secs[-1].title == "Menu > Drinks" and secs[-1].text == "Tea 50"


def test_pdf_headings_flow_across_pages():
    secs = load_file(KNOWLEDGE / "rooms-packages.en.pdf")
    royal = next(s for s in secs if s.title.endswith("Royal Bay Suite"))
    assert "110 m²" in royal.text
    assert "ﬁ" not in "".join(s.text for s in secs)  # ligatures normalised
    assert all(s.page in (1, 2, None) for s in secs)


def test_docx_arabic():
    secs = load_file(KNOWLEDGE / "rooms-packages.ar.docx")
    villa = next(s for s in secs if "الفيلا الرئاسية" in s.title)
    assert "35,000" in villa.text


def test_unsupported(tmp_path):
    p = tmp_path / "x.xyz"
    p.write_text("hi")
    with pytest.raises(LoaderError):
        load_file(p)
