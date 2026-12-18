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

from .words import MONTHS, NUMBER_WORDS, from_words, parse_month_date, to_words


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


# ------------------------------------------------------- checks on the text itself

_PAIR = re.compile(r"\b(" + NUMBER_WORDS + r") \((\d+)\)", flags=re.IGNORECASE)
_OCR_FIGURE = re.compile(r"\(([\dOlIS]{1,4})\)|\$([\d,OlIS]+\d?)")
_OCR_DIGITS = str.maketrans({"O": "0", "l": "1", "I": "1", "S": "5"})


def figure_conflicts(text: str) -> list[str]:
    """Every "words (figure)" pair where the words and the figure disagree."""
    found = []
    for m in _PAIR.finditer(text):
        words = from_words(m.group(1))
        if words is not None and words != int(m.group(2)):
            found.append(f"{m.group(1)} ({m.group(2)})")
    return found


def repair_ocr(text: str) -> str:
    """Undo the usual OCR swaps inside figures and dollar amounts only."""

    def fix(m: re.Match) -> str:
        return m.group(0).translate(_OCR_DIGITS)

    return _OCR_FIGURE.sub(fix, text)


def confirmed_by_words(value: object, text: str) -> bool:
    """True when a number is also written out in words in the same text."""
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value < 1000:
        return False
    return re.search(rf"\b{re.escape(to_words(value))}\b", text, re.IGNORECASE) is not None


def grounded(name: str, value: object, text: str) -> bool:
    """Is a value backed by the document text? A guard against a reader, above all a
    hosted one, returning a figure or a name that the agreement never states."""
    if value is None or isinstance(value, bool):
        return True
    low = text.lower()
    if isinstance(value, int):
        candidates = {value}
        if name == "initial_term_months" and value % 12 == 0:
            candidates.add(value // 12)
        for n in candidates:
            if re.search(rf"(?<![\d,]){n}(?![\d,])", text) or f"{n:,}" in text:
                return True
            if n < 1000 and re.search(rf"\b{re.escape(to_words(n))}\b", low):
                return True
        return False
    if name == "effective_date":
        try:
            d = date.fromisoformat(str(value))
        except ValueError:
            return False
        return str(d.year) in text and MONTHS[d.month - 1] in text
    # A name must appear as whole words, not inside a longer word.
    return re.search(rf"(?<!\w){re.escape(str(value))}(?!\w)", text) is not None
