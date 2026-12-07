from app.services.stream_filter import StreamFilter, parse_meta, strip_citations


def run(chunks):
    f = StreamFilter()
    out = "".join(f.feed(c) for c in chunks)
    res = f.finish()
    return out + res.visible, res


def test_citations_split_across_chunks_are_hidden():
    text, res = run(
        ["Check-in is at 3", " PM [", "c1", "] and pool [c2, c", "3].", "\n<<<META>>>", '{"answered": true}']
    )
    assert text == "Check-in is at 3 PM and pool."
    assert res.cited == ["c1", "c2", "c3"]
    assert res.meta == {"answered": True}


def test_marker_split_and_fenced_json():
    text, res = run(["Hello", "\n<<<ME", "TA>>>```json\n", '{"handoff": "spa"}', "\n```"])
    assert text == "Hello"
    assert res.meta["handoff"] == "spa"


def test_no_meta_and_plain_brackets_kept():
    text, res = run(["Rooms [see below] cost from ", "4,200 EGP."])
    assert text == "Rooms [see below] cost from 4,200 EGP."
    assert res.meta == {}


def test_labelled_and_arabic_comma_citations():
    assert strip_citations("Yes [id: c1] and [c2، c3].") == "Yes and."
    assert parse_meta("garbage") == {}
