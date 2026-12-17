from clausewright.readers import CAREFUL, FAST


def no_lookup(_):
    return ""


def test_fast_reads_digits_in_parentheses():
    r = FAST["payment_terms_days"](
        "Buyer shall pay each undisputed invoice within thirty (30) days."
    )
    assert r.value == 30 and r.confidence >= 0.8


def test_fast_flags_number_words():
    r = FAST["payment_terms_days"](
        "Buyer shall pay each undisputed invoice within forty-five days."
    )
    assert r.value is None and r.confidence < 0.8


def test_careful_reads_number_words():
    r = CAREFUL["payment_terms_days"]("within forty-five days of receipt", no_lookup)
    assert r.value == 45


def test_term_in_years_is_months():
    r = FAST["initial_term_months"]("continues for an initial term of three (3) years")
    assert r.value == 36


def test_careful_longhand_date():
    text = 'entered into as of the 3rd day of March, 2026 (the "Effective Date")'
    assert FAST["effective_date"](text).value is None
    assert CAREFUL["effective_date"](text, no_lookup).value == "2026-03-03"


def test_cap_cross_reference_follows_lookup():
    clause = "total liability shall not exceed the Annual Fees paid or payable in the twelve"
    pricing = 'Buyer shall pay Supplier annual fees of $412,000 (the "Annual Fees"), invoiced'
    assert FAST["liability_cap_usd"](clause).value is None
    seen = []
    r = CAREFUL["liability_cap_usd"](clause, lambda s: seen.append(s) or pricing)
    assert r.value == 412_000
    assert seen == ["PRICING AND FEES"]


def test_formula_cap_never_auto_accepted():
    clause = "shall not exceed the greater of $250,000 and the Annual Fees"
    assert FAST["liability_cap_usd"](clause).confidence < 0.8
    assert CAREFUL["liability_cap_usd"](clause, no_lookup).confidence < 0.8


def test_no_renewal_means_no_notice():
    r = FAST["renewal_notice_days"]("This Agreement shall not renew automatically.")
    assert r.value is None and r.confidence >= 0.8


def test_careful_reads_number_words_with_and():
    r = CAREFUL["payment_terms_days"]("within one hundred and twenty days of receipt", no_lookup)
    assert r.value == 120


def test_impossible_dates_are_unreadable_not_fatal():
    fast = FAST["effective_date"]('entered into as of February 30, 2026 (the "Effective Date")')
    assert fast.value is None and fast.confidence < 0.8
    careful = CAREFUL["effective_date"]("as of the 30th day of February, 2026", no_lookup)
    assert careful.value is None and careful.confidence < 0.8
