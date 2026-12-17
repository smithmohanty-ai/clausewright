from clausewright.segment import segment


def test_sections_and_clauses(corpus):
    doc = segment("doc-06", (corpus / "doc-06.txt").read_text())
    assert doc.title == "SUPPLY AGREEMENT"
    for name in [
        "PREAMBLE",
        "DEFINITIONS",
        "TERM",
        "PAYMENT",
        "LIMITATION OF LIABILITY",
        "GOVERNING LAW",
        "AMENDMENT NO. 1",
        "SIGNATURES",
    ]:
        assert name in doc.sections
    assert doc.clause("4.2").text.startswith("Buyer shall pay")


def test_amendment_parsed(corpus):
    doc = segment("doc-06", (corpus / "doc-06.txt").read_text())
    [(target, old, new)] = doc.amendments()
    assert target == "4.2"
    assert old.endswith("days") and new.endswith("days") and old != new


def test_no_amendments_in_plain_doc(corpus):
    assert segment("doc-01", (corpus / "doc-01.txt").read_text()).amendments() == []
