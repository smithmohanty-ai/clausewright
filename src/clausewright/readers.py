"""Field readers.

Two readers share one interface. The fast reader handles the common phrasing and says how
sure it is. The careful reader runs only on clauses the fast reader flagged: it reads
number words, terms in years, longhand dates, applies amendments and follows a
cross-reference to another section. Neither reader calls a network service; a hosted
reader can implement the same interface later.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from .words import MONTHS, NUMBER_WORDS, from_words, parse_month_date


@dataclass
class Reading:
    value: object
    confidence: float
    evidence: str = ""
    reason: str = ""


Lookup = Callable[[str], str]

PAREN_NUMBER = r"[a-z\- ]*\((\d+)\)"


# ---------------------------------------------------------------- fast reader


def fast_supplier(text: str) -> Reading:
    m = re.search(r'by and between (.+?), an? [A-Za-z ]+? corporation \("Supplier"\)', text)
    if not m:
        return Reading(None, 0.0, reason="no supplier party found")
    return Reading(m.group(1), 0.95, m.group(0))


def fast_effective_date(text: str) -> Reading:
    m = re.search(r"as of ([A-Z][a-z]+ \d{1,2}, \d{4})", text)
    if not m:
        return Reading(None, 0.0, reason="effective date not in Month D, YYYY form")
    d = parse_month_date(m.group(1))
    if d is None:
        return Reading(None, 0.0, m.group(0), "unreadable date")
    return Reading(d.isoformat(), 0.95, m.group(0))


def fast_initial_term_months(text: str) -> Reading:
    m = re.search(r"initial term of " + PAREN_NUMBER + r" (months|years)", text)
    if not m:
        return Reading(None, 0.0, reason="initial term has no figure in digits")
    n = int(m.group(1))
    return Reading(n * 12 if m.group(2) == "years" else n, 0.9, m.group(0))


def fast_governing_law(text: str) -> Reading:
    m = re.search(r"laws of the State of ([A-Z][a-zA-Z ]+?)[.,]", text)
    if not m:
        return Reading(None, 0.0, reason="no governing law clause")
    return Reading(m.group(1), 0.95, m.group(0))


def fast_auto_renewal(text: str) -> Reading:
    if re.search(r"shall automatically renew", text):
        return Reading(True, 0.95, "shall automatically renew")
    if re.search(r"shall not renew automatically", text):
        return Reading(False, 0.95, "shall not renew automatically")
    return Reading(None, 0.0, reason="renewal language not recognised")


def fast_renewal_notice_days(text: str) -> Reading:
    if re.search(r"shall not renew automatically", text):
        return Reading(None, 0.95, "shall not renew automatically", "no renewal, no notice")
    m = re.search(r"at least " + PAREN_NUMBER + r" days", text)
    if not m:
        return Reading(None, 0.0, reason="notice period has no figure in digits")
    return Reading(int(m.group(1)), 0.9, m.group(0))


def fast_payment_terms_days(text: str) -> Reading:
    m = re.search(r"within " + PAREN_NUMBER + r" days", text)
    if not m:
        return Reading(None, 0.0, reason="payment period has no figure in digits")
    return Reading(int(m.group(1)), 0.9, m.group(0))


def fast_liability_cap_usd(text: str) -> Reading:
    if re.search(r"greater of|lesser of", text):
        return Reading(None, 0.2, "greater of", "cap is a formula")
    m = re.search(r"shall not exceed \$([\d,]+)", text)
    if m:
        return Reading(int(m.group(1).replace(",", "")), 0.9, m.group(0))
    if "Annual Fees" in text:
        return Reading(None, 0.2, "Annual Fees", "cap points at another section")
    return Reading(None, 0.0, reason="no liability cap found")


FAST: dict[str, Callable[[str], Reading]] = {
    "supplier": fast_supplier,
    "effective_date": fast_effective_date,
    "initial_term_months": fast_initial_term_months,
    "governing_law": fast_governing_law,
    "auto_renewal": fast_auto_renewal,
    "renewal_notice_days": fast_renewal_notice_days,
    "payment_terms_days": fast_payment_terms_days,
    "liability_cap_usd": fast_liability_cap_usd,
}


# ------------------------------------------------------------- careful reader


def _number(text: str) -> int | None:
    """Digits in parentheses first, then number words."""
    m = re.search(r"\((\d+)\)", text)
    if m:
        return int(m.group(1))
    m = re.search(NUMBER_WORDS, text, flags=re.IGNORECASE)
    return from_words(m.group(0)) if m else None


def careful_effective_date(text: str, lookup: Lookup) -> Reading:
    fast = fast_effective_date(text)
    if fast.value is not None:
        return fast
    m = re.search(r"as of the (\d{1,2})(?:st|nd|rd|th) day of ([A-Z][a-z]+), (\d{4})", text)
    if m and m.group(2) in MONTHS:
        try:
            d = date(int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1)))
        except ValueError:
            return Reading(None, 0.0, m.group(0), "effective date is not a real date")
        return Reading(d.isoformat(), 0.9, m.group(0))
    return Reading(None, 0.0, reason="effective date still unreadable")


def careful_initial_term_months(text: str, lookup: Lookup) -> Reading:
    m = re.search(r"initial term of (.+?) (months|years)", text)
    if not m:
        return Reading(None, 0.0, reason="no initial term")
    n = _number(m.group(1))
    if n is None:
        return Reading(None, 0.0, m.group(0), "term figure unreadable")
    return Reading(n * 12 if m.group(2) == "years" else n, 0.9, m.group(0))


def careful_renewal_notice_days(text: str, lookup: Lookup) -> Reading:
    if re.search(r"shall not renew automatically", text):
        return Reading(None, 0.95, "shall not renew automatically", "no renewal, no notice")
    m = re.search(r"at least (.+?) days", text)
    n = _number(m.group(1)) if m else None
    if n is None:
        return Reading(None, 0.0, reason="notice period unreadable")
    return Reading(n, 0.9, m.group(0))


def careful_payment_terms_days(text: str, lookup: Lookup) -> Reading:
    m = re.search(r"within (.+?) days", text)
    n = _number(m.group(1)) if m else None
    if n is None:
        return Reading(None, 0.0, reason="payment period unreadable")
    return Reading(n, 0.9, m.group(0))


def careful_liability_cap_usd(text: str, lookup: Lookup) -> Reading:
    if re.search(r"greater of|lesser of", text):
        # Which limb applies depends on fees paid at claim time: a person decides.
        return Reading(None, 0.3, "greater of", "formula cap: a reviewer confirms the limb")
    m = re.search(r"shall not exceed \$([\d,]+)", text)
    if m:
        return Reading(int(m.group(1).replace(",", "")), 0.9, m.group(0))
    if "Annual Fees" in text:
        fees = re.search(
            r'annual fees of \$([\d,]+) \(the "Annual Fees"\)',
            lookup("PRICING AND FEES"),
        )
        if fees:
            return Reading(int(fees.group(1).replace(",", "")), 0.85, fees.group(0))
        return Reading(None, 0.0, reason="Annual Fees not defined in Pricing")
    return Reading(None, 0.0, reason="no liability cap found")


def _careful_from_fast(
    fn: Callable[[str], Reading],
) -> Callable[[str, Lookup], Reading]:
    return lambda text, lookup: fn(text)


CAREFUL: dict[str, Callable[[str, Lookup], Reading]] = {
    "supplier": _careful_from_fast(fast_supplier),
    "effective_date": careful_effective_date,
    "initial_term_months": careful_initial_term_months,
    "governing_law": _careful_from_fast(fast_governing_law),
    "auto_renewal": _careful_from_fast(fast_auto_renewal),
    "renewal_notice_days": careful_renewal_notice_days,
    "payment_terms_days": careful_payment_terms_days,
    "liability_cap_usd": careful_liability_cap_usd,
}
