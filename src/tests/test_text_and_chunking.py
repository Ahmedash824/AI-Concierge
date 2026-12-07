from ingestion.chunking import chunk_sections, split_text
from ingestion.normalize import detect_language, normalize_ar, tokenize
from models.db_schemas.chunk import Section


def test_detect_language():
    assert detect_language("What time is check-in?") == "en"
    assert detect_language("امتى ميعاد التشيك إن؟") == "ar"
    assert detect_language("Quelle est l'heure du petit déjeuner à l'hôtel?") == "other"
    assert detect_language("Привет, как дела?") == "other"
    assert detect_language("12:30") == "en"


def test_normalize_ar():
    assert normalize_ar("إِفْطَار") == "افطار"
    assert normalize_ar("مكتبة") == "مكتبه"
    assert normalize_ar("مستشفى") == "مستشفي"
    assert normalize_ar("٣٥ ـــ") == "35 "


def test_tokenize_strips_prefixes_and_stopwords():
    assert tokenize("ما هي مواعيد المطعم؟") == ["مواعيد", "مطعم"]
    assert tokenize("والمسبح") == ["مسبح"]
    assert tokenize("What are the rooms?") == ["room"]
    assert tokenize("Is breakfast included") == ["breakfast", "included"]


def test_split_text_respects_size_and_overlap():
    paras = [f"Paragraph {i} " + "word " * 30 for i in range(10)]
    chunks = split_text("\n\n".join(paras), size=400, overlap=200)
    assert len(chunks) > 1
    assert all(len(c) <= 400 + 10 for c in chunks)
    # consecutive chunks share the overlap paragraph
    assert chunks[0].split("\n\n")[-1] == chunks[1].split("\n\n")[0]


def test_long_sentence_is_hard_wrapped():
    chunks = split_text("x" * 50 + " " + "y" * 2000, size=300, overlap=0)
    assert all(len(c) <= 300 for c in chunks)


def test_chunk_sections_metadata_and_stable_ids():
    sections = [
        Section("Pool opens at 8 AM.", title="Guide > Pools", page=2),
        Section("المسبح يفتح الساعة 8", title="دليل"),
    ]
    a = chunk_sections(sections, "guide.md")
    b = chunk_sections(sections, "guide.md")
    assert [c.id for c in a] == [c.id for c in b]
    assert a[0].lang == "en" and a[1].lang == "ar"
    assert a[0].page == 2 and a[0].section == "Guide > Pools"
    assert a[0].search_text.startswith("Guide > Pools")
