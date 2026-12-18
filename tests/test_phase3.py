"""Phase 3: paginated and scanned agreements, reader fallback and grounding.

The committed 25-agreement corpus is used as is, so these tests check the same files
the README results come from.
"""

import json
import time

import pytest
from conftest import ROOT

from clausewright.evaluate import Score, load_label, score
from clausewright.hosted import HostedReader, ReaderCallError, ReaderConfig, ReaderConfigError
from clausewright.pipeline import Supervisor, load_manifests, run_baseline
from clausewright.readers import CAREFUL, Reading, figure_conflicts, grounded, repair_ocr
from clausewright.segment import segment

CORPUS = ROOT / "corpus"


def doc_with(trap: str) -> tuple[str, str]:
    for p in sorted(CORPUS.glob("*.label.json")):
        if json.loads(p.read_text())["trap"] == trap:
            doc = p.name.replace(".label.json", "")
            return doc, (CORPUS / f"{doc}.txt").read_text()
    raise LookupError(trap)


def run_corpus(fn) -> tuple[Score, dict]:
    total, results = Score(), {}
    for path in sorted(CORPUS.glob("doc-*.txt")):
        results[path.stem] = fn(path.stem, path.read_text())
        total.add(score(results[path.stem], load_label(path)))
    return total, results


# ----------------------------------------------------------- the 25-agreement run


def test_supervisor_on_25_agreements_has_no_escaped_errors(supervisor):
    total, _ = run_corpus(supervisor.run)
    assert total.total == 200
    assert total.escaped == 0
    assert (total.correct, total.review) == (194, 6)


def test_review_goes_exactly_where_the_labels_expect(supervisor):
    _, results = run_corpus(supervisor.run)
    for doc_id, r in results.items():
        expected = set(load_label(CORPUS / f"{doc_id}.txt")["expect_review"])
        got = {k for k, f in r.fields.items() if f.status == "needs_review"}
        assert got == expected, doc_id


def test_baseline_on_25_agreements_lets_errors_through(meter):
    total, _ = run_corpus(lambda d, t: run_baseline(d, t, meter))
    assert total.escaped >= 30


# ------------------------------------------------------------------ the new traps


def test_clause_split_by_a_page_break_is_joined(supervisor):
    doc_id, text = doc_with("split_clause")
    clause = segment(doc_id, text).clause("4.2")
    assert "Page 1 of 2" not in clause.text and clause.text.endswith("days of receipt.")
    f = supervisor.run(doc_id, text).fields["payment_terms_days"]
    assert f.status == "accepted"
    assert f.value == load_label(CORPUS / f"{doc_id}.txt")["fields"]["payment_terms_days"]


def test_two_amendments_apply_in_order(supervisor):
    doc_id, text = doc_with("two_amendments")
    f = supervisor.run(doc_id, text).fields["payment_terms_days"]
    assert f.status == "resolved_by_reread"
    assert f.value == load_label(CORPUS / f"{doc_id}.txt")["fields"]["payment_terms_days"]


def test_scanned_page_figures_are_repaired_but_need_words_to_confirm(supervisor):
    doc_id, text = doc_with("scanned_page")
    doc = segment(doc_id, text)
    assert doc.clause("4.2").ocr and doc.clause("5.1").ocr and not doc.clause("6.1").ocr
    r = supervisor.run(doc_id, text)
    label = load_label(CORPUS / f"{doc_id}.txt")["fields"]
    pay = r.fields["payment_terms_days"]
    assert (pay.status, pay.value) == ("resolved_by_reread", label["payment_terms_days"])
    cap = r.fields["liability_cap_usd"]
    assert cap.status == "needs_review"
    assert "OCR figure with no words" in cap.flag_reason


def test_ocr_repair_touches_figures_only():
    assert repair_ocr("within sixty (6O) days, cap $SOO,OOO. Supplier") == (
        "within sixty (60) days, cap $500,000. Supplier"
    )


def test_ocr_clause_is_flagged_even_when_the_fast_reader_is_sure(supervisor):
    """`$2SO,OOO` reads as $2 with high confidence; the OCR flag is what stops it."""
    text = doc_with("scanned_page")[1].replace("$SOO,OOO", "$2SO,OOO")
    text = text.replace("$l,OOO,OOO", "$2SO,OOO").replace("$7SO,OOO", "$2SO,OOO")
    cap = supervisor.run("ocr-probe", text).fields["liability_cap_usd"]
    assert cap.status == "needs_review"


# DOC-11: a rotated page with no text layer
def test_unreadable_page_sends_its_fields_to_review_without_a_reread(supervisor):
    doc_id, text = doc_with("unreadable_page")
    r = supervisor.run(doc_id, text)
    for name in ("payment_terms_days", "liability_cap_usd"):
        assert r.fields[name].status == "needs_review"
        assert "page 2: rotated scan, no text layer" in r.fields[name].flag_reason
    assert not [s for s in r.steps if s["step"] == "reread"]
    assert r.fields["governing_law"].status == "accepted"


# DOC-14: numbers checked against the full text
def test_words_and_figure_that_disagree_go_to_review(supervisor):
    doc_id, text = doc_with("figure_conflict")
    f = supervisor.run(doc_id, text).fields["payment_terms_days"]
    assert f.status == "needs_review"
    assert "words and figure disagree" in f.flag_reason
    assert figure_conflicts("thirty (60) days; one (1) year") == ["thirty (60)"]


def test_grounding():
    text = "pay within forty-five (45) days; cap $750,000; term of two (2) years; June 3, 2026"
    assert grounded("payment_terms_days", 45, text)
    assert grounded("liability_cap_usd", 750_000, text)
    assert grounded("initial_term_months", 24, text)
    assert grounded("effective_date", "2026-06-03", text)
    assert not grounded("payment_terms_days", 60, text)
    assert not grounded("liability_cap_usd", 75_000, text)
    assert not grounded("governing_law", "Nevada", text)


def test_invented_value_from_a_reader_is_not_accepted(meter):
    """A re-read reader that returns a figure the agreement never states."""
    doc_id, text = doc_with("payment_in_words")
    liar = dict(CAREFUL)
    liar["payment_terms_days"] = lambda t, lookup: Reading(37, 0.99, "within thirty-seven")
    sup = Supervisor(load_manifests(), meter, careful=[("liar", liar)])
    f = sup.run(doc_id, text).fields["payment_terms_days"]
    assert f.status == "needs_review" and "not found in the clause" in f.flag_reason


def test_value_stated_elsewhere_in_the_contract_does_not_ground_a_field(meter):
    """A figure from another clause must not support this field."""
    import re as _re

    doc_id, text = doc_with("payment_in_words")
    manifest = next(m for m in load_manifests() if "payment_terms_days" in m["fields"])
    own = segment(doc_id, text).section_text(manifest["fields"]["payment_terms_days"])
    elsewhere = next(
        int(n)
        for n in _re.findall(r"(?<![\d,])(\d{2,3})(?![\d,])", text)
        if not grounded("payment_terms_days", int(n), own)
    )
    liar = dict(CAREFUL)
    liar["payment_terms_days"] = lambda t, lookup: Reading(elsewhere, 0.99, str(elsewhere))
    sup = Supervisor(load_manifests(), meter, careful=[("liar", liar)])
    f = sup.run(doc_id, text).fields["payment_terms_days"]
    assert grounded("payment_terms_days", elsewhere, text)  # in the contract ...
    assert f.status == "needs_review"  # ... but not in the clause, so a person sees it


# DOC-08: fallback when the re-read reader times out or fails
def _slow(text, lookup):
    time.sleep(1.0)
    return Reading(45, 0.99, "x")


def _down(text, lookup):
    raise ReaderCallError("HTTP 503 Service Unavailable")


def test_reread_timeout_falls_back_to_the_local_reader(meter):
    doc_id, text = doc_with("payment_in_words")
    slow = {name: _slow for name in CAREFUL}
    sup = Supervisor(
        load_manifests(),
        meter,
        careful=[("hosted", slow), ("local", CAREFUL)],
        reread_timeout_s=0.05,
    )
    r = sup.run(doc_id, text)
    f = r.fields["payment_terms_days"]
    assert f.status == "resolved_by_reread"
    assert f.value == load_label(CORPUS / f"{doc_id}.txt")["fields"]["payment_terms_days"]
    step = next(s for s in r.steps if s["step"] == "reread")
    assert "fell back after hosted: ReaderTimeout" in step["detail"]


def test_every_reader_down_sends_the_field_to_review(meter):
    doc_id, text = doc_with("payment_in_words")
    sup = Supervisor(load_manifests(), meter, careful=[("hosted", {n: _down for n in CAREFUL})])
    f = sup.run(doc_id, text).fields["payment_terms_days"]
    assert f.status == "needs_review"
    assert "re-read failed: hosted: ReaderCallError" in f.flag_reason


# ------------------------------------------------------------------ hosted reader

ENV = {
    "CLAUSEWRIGHT_READER_BASE_URL": "https://reader.example.test/v1",
    "CLAUSEWRIGHT_READER_MODEL": "small",
    "CLAUSEWRIGHT_READER_API_KEY": "test-key-not-real",
}


def hosted(answer: dict, seen=None) -> HostedReader:
    def transport(url, headers, body, timeout):
        if seen is not None:
            seen.append((url, json.loads(body)))
        return {"choices": [{"message": {"content": json.dumps(answer)}}]}

    return HostedReader(ReaderConfig.from_env(ENV), transport=transport)


def test_hosted_reader_config():
    with pytest.raises(ReaderConfigError, match="CLAUSEWRIGHT_READER_API_KEY"):
        ReaderConfig.from_env({k: v for k, v in ENV.items() if "KEY" not in k})
    with pytest.raises(ReaderConfigError, match="https"):
        ReaderConfig.from_env({**ENV, "CLAUSEWRIGHT_READER_BASE_URL": "http://x"})
    assert "test-key" not in repr(ReaderConfig.from_env(ENV))


def test_hosted_reader_reads_and_sends_only_the_clause():
    seen = []
    clause = "Buyer shall pay each undisputed invoice within forty-five days of receipt."
    r = hosted({"value": 45, "confidence": 0.9, "evidence": "within forty-five days"}, seen)
    reading = r.careful()["payment_terms_days"](clause, lambda s: "")
    assert (reading.value, reading.confidence) == (45, 0.9)
    url, body = seen[0]
    assert url.endswith("/chat/completions") and body["model"] == "small"
    assert clause in body["messages"][1]["content"]
    assert "SUPPLY AGREEMENT" not in body["messages"][1]["content"]


def test_hosted_reader_evidence_must_be_in_the_clause():
    r = hosted({"value": 60, "confidence": 0.95, "evidence": "within sixty days"})
    reading = r.read("payment_terms_days", "within forty-five days of receipt.")
    assert reading.value is None and reading.reason == "evidence not found in the clause"


def test_hosted_reader_bad_reply_is_an_error():
    def transport(*a):
        return {"choices": [{"message": {"content": "sure, it is 45"}}]}

    r = HostedReader(ReaderConfig.from_env(ENV), transport=transport)
    with pytest.raises(ReaderCallError):
        r.read("payment_terms_days", "within forty-five days")


def test_run_with_hosted_reader_and_no_config_exits_cleanly(tmp_path, monkeypatch):
    from clausewright.cli import main

    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(SystemExit, match="CLAUSEWRIGHT_READER_BASE_URL"):
        main(["run", "--reader", "hosted", "--ledger", str(tmp_path / "l.db")])


def test_hosted_reader_rejects_wrong_types_and_evidence_that_does_not_state_the_value():
    clause = "Buyer shall pay each undisputed invoice within forty-five (45) days of receipt."
    wrong_type = hosted({"value": "45", "confidence": 0.9, "evidence": "within forty-five (45)"})
    assert wrong_type.read("payment_terms_days", clause).value is None
    other_value = hosted({"value": 90, "confidence": 0.9, "evidence": "within forty-five (45)"})
    r = other_value.read("payment_terms_days", clause)
    assert r.value is None and r.reason == "evidence does not state the value"
    too_short = hosted({"value": 45, "confidence": 0.9, "evidence": "45"})
    assert too_short.read("payment_terms_days", clause).value is None
    renewal = hosted({"value": "yes", "confidence": 0.9, "evidence": "shall automatically renew"})
    assert renewal.read("auto_renewal", "This Agreement shall automatically renew.").value is None


def test_grounding_needs_whole_words_for_names():
    assert not grounded("governing_law", "York", "laws of the State of New Yorkshire")
    assert grounded("governing_law", "New York", "laws of the State of New York.")
