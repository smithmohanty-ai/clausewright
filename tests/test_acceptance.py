"""The acceptance policy on single clauses, without a corpus or a Supervisor."""

from clausewright import acceptance as a
from clausewright.readers import Reading
from clausewright.segment import segment

CONTRACT = """SUPPLY AGREEMENT

3. PRICING AND FEES
3.1 Buyer shall pay Supplier annual fees of $527,000.

4. PAYMENT
4.1 Supplier shall invoice Buyer monthly.
4.2 Buyer shall pay each undisputed invoice within {payment} days of receipt.
"""


def doc(payment="sixty (60)"):
    return segment("t", CONTRACT.format(payment=payment))


def flag(d, value, confidence=0.95, evidence="within"):
    reading = Reading(value, confidence, evidence)
    clause_id = d.clause_for("PAYMENT", "undisputed")
    return a.fast_flag(d, "payment_terms_days", "PAYMENT", reading, clause_id, 0.8, set())


def test_clean_clause_is_accepted():
    assert flag(doc(), 60) is None


def test_low_confidence_is_flagged():
    assert flag(doc(), 60, confidence=0.4).kind == a.LOW_CONFIDENCE


def test_value_from_another_section_is_not_grounded():
    # 527 appears in the pricing section, not in payment.
    f = flag(doc(), 527_000)
    assert f.kind == a.UNGROUNDED


def test_words_and_figure_conflict_is_flagged():
    f = flag(doc("thirty (60)"), 60)
    assert f.kind == a.FIGURE_CONFLICT and "thirty (60)" in f.reason


def test_words_and_figure_conflict_always_goes_to_a_person():
    """Decision: no reader, however confident, settles which number the parties meant."""
    d = doc("thirty (60)")
    clause_id = d.clause_for("PAYMENT", "undisputed")
    view = a.reread_view(d, "PAYMENT", clause_id)
    first = a.Flag(a.FIGURE_CONFLICT, "words and figure disagree: thirty (60)")
    for value in (30, 60):
        ok, why = a.reread_verdict(
            "payment_terms_days", Reading(value, 0.99, "within"), view, "", 0.8, first
        )
        assert not ok and why == "a person decides which one controls"


def test_reread_grounds_in_the_clause_or_what_it_cited():
    d = doc()
    view = a.reread_view(d, "PAYMENT", d.clause_for("PAYMENT", "undisputed"))
    ok, why = a.reread_verdict(
        "payment_terms_days", Reading(45, 0.99, "x"), view, "", 0.8, a.Flag(a.OCR, "")
    )
    assert not ok and "not found" in why
    ok, _ = a.reread_verdict(
        "payment_terms_days",
        Reading(45, 0.99, "x"),
        view,
        "Schedule B: forty-five (45) days",
        0.8,
        a.Flag(a.OCR, ""),
    )
    assert ok


def test_unapplied_amendment_goes_to_review():
    text = CONTRACT.format(payment="sixty (60)") + (
        "\nAMENDMENT NO. 1\nA1.1 Section 4.2 is amended by replacing "
        '"ninety (90) days" with "thirty (30) days".\n'
    )
    d = segment("t", text)
    assert d.amendments(), "the amendment was parsed"
    view = a.reread_view(d, "PAYMENT", "4.2")
    assert not view.amendments_applied
    ok, why = a.reread_verdict(
        "payment_terms_days", Reading(30, 0.99, "x"), view, "", 0.8, a.Flag(a.AMENDED, "")
    )
    assert not ok and why == "amendment text not found in the clause"


def test_applied_amendment_is_what_the_reread_sees():
    text = CONTRACT.format(payment="sixty (60)") + (
        "\nAMENDMENT NO. 1\nA1.1 Section 4.2 is amended by replacing "
        '"sixty (60) days" with "thirty (30) days".\n'
    )
    view = a.reread_view(segment("t", text), "PAYMENT", "4.2")
    assert view.amendments_applied and "thirty (30) days" in view.text


def test_a_correction_is_checked_against_the_text():
    text = CONTRACT.format(payment="sixty (60)")
    assert a.supported_by("payment_terms_days", 60, text)
    assert not a.supported_by("payment_terms_days", 91, text)
