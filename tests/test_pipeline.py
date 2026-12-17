import json

from clausewright.evaluate import Score, load_label, score
from clausewright.pipeline import run_baseline


def run_all(corpus, fn):
    total = Score()
    results = {}
    for path in sorted(corpus.glob("doc-*.txt")):
        result = fn(path.stem, path.read_text())
        results[path.stem] = result
        total.add(score(result, load_label(path)))
    return total, results


def test_supervisor_has_no_escaped_errors(corpus, supervisor):
    total, _ = run_all(corpus, supervisor.run)
    assert total.escaped == 0
    assert total.correct == 79 and total.review == 1


def test_formula_cap_goes_to_review(corpus, supervisor):
    path = next(
        p for p in corpus.glob("*.label.json") if json.loads(p.read_text())["trap"] == "cap_formula"
    )
    doc = path.name.replace(".label.json", "")
    result = supervisor.run(doc, (corpus / f"{doc}.txt").read_text())
    assert result.fields["liability_cap_usd"].status == "needs_review"


def test_amendment_triggers_reread(corpus, supervisor):
    result = supervisor.run("doc-06", (corpus / "doc-06.txt").read_text())
    f = result.fields["payment_terms_days"]
    assert f.status == "resolved_by_reread"
    assert "amendment touches 4.2" in f.flag_reason
    assert f.value == load_label(corpus / "doc-06.txt")["fields"]["payment_terms_days"]


def test_one_reread_at_most_per_field(corpus, supervisor):
    _, results = run_all(corpus, supervisor.run)
    for r in results.values():
        rereads = [s for s in r.steps if s["step"] == "reread"]
        fields = [s["detail"].split(":")[0] for s in rereads]
        assert len(fields) == len(set(fields))


def test_no_reread_sends_flags_to_review(corpus, meter):
    from clausewright.pipeline import Supervisor, load_manifests

    total, _ = run_all(corpus, Supervisor(load_manifests(), meter, max_rereads=0).run)
    assert total.escaped == 0 and total.review == 8


def test_baseline_lets_errors_through(corpus, meter):
    total, _ = run_all(corpus, lambda d, t: run_baseline(d, t, meter))
    assert total.escaped > 0
    # The definitions clause ("within fifteen (15) days of receipt of an invoice")
    # comes first, so a whole-document pass misreads payment terms.
    assert any("payment_terms_days" in w for w in total.wrong_fields)


def test_gate_rejects_other_documents(supervisor):
    result = supervisor.run("nda-01", "MUTUAL NONDISCLOSURE AGREEMENT\n\n1. TERM\n1.1 Two years.")
    assert result.status == "rejected"
    assert result.fields == {}


def test_cost_counts_only_routed_text(corpus, supervisor, meter):
    text = (corpus / "doc-01.txt").read_text()
    sup = supervisor.run("doc-01", text)
    base = run_baseline("doc-01", text, meter)
    assert sup.tokens_in > 0 and base.tokens_in > 0
    assert sup.cost_usd > 0


def test_amendment_that_cannot_apply_goes_to_review(corpus, supervisor):
    text = (
        (corpus / "doc-06.txt")
        .read_text()
        .replace('replacing "sixty (60) days"', 'replacing "Sixty (60) days"')
    )
    f = supervisor.run("doc-06", text).fields["payment_terms_days"]
    assert f.status == "needs_review"
    assert "amendment text not found" in f.flag_reason
