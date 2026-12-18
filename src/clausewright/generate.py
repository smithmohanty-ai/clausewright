"""Seeded generator for synthetic supply agreements and their labels.

Every company and figure is invented. Fernhill Supply Co. is always the buyer.
Each document carries the traps that real agreements carry: numbers written only in
words, terms in years, a liability cap that points at another section, amendments
that change an earlier clause, and dates written out longhand. From document 11 on they
also carry what scanned and paginated files do to text: a clause split by a page break,
two amendments to one clause, a page that came from OCR, a figure that disagrees with
its words, and a page with no text layer at all.
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from .words import legal_date, ordinal_date, to_words

BUYER = "Fernhill Supply Co."

SUPPLIERS = [
    "Brackenridge Packaging Inc.",
    "Larkspur Freight Systems Inc.",
    "Ostrander Cold Chain Inc.",
    "Pell & Wythe Industrial Inc.",
    "Quarry Lane Fasteners Inc.",
    "Tamsin Ridge Logistics Inc.",
    "Halvorsen Pallet Works Inc.",
    "Corvid Labelworks Inc.",
    "Marlow Bay Plastics Inc.",
    "Wrenfield Corrugated Inc.",
]
STATES = ["Delaware", "New York", "Illinois", "Ohio", "Texas", "Oregon"]

# One trap per document. The first ten documents carry the phase 1 traps, the next five the
# paginated and scanned traps; documents 16 to 25 repeat the cycle with other figures.
TRAPS = [
    "plain",
    "term_in_years",
    "payment_in_words",
    "no_auto_renewal",
    "cap_cross_reference",
    "amended_payment",
    "notice_in_words",
    "amended_notice",
    "cap_formula",
    "longhand_date",
    "split_clause",
    "two_amendments",
    "scanned_page",
    "figure_conflict",
    "unreadable_page",
]

# Fields a person must see, by trap: the pipeline is right to send these to review.
EXPECT_REVIEW = {
    "cap_formula": ["liability_cap_usd"],
    "scanned_page": ["liability_cap_usd"],
    "figure_conflict": ["payment_terms_days"],
    "unreadable_page": ["payment_terms_days", "liability_cap_usd"],
}

# What OCR does to digits on the scanned page.
OCR = str.maketrans({"0": "O", "1": "l", "5": "S"})

FIELDS = [
    "supplier",
    "effective_date",
    "initial_term_months",
    "governing_law",
    "auto_renewal",
    "renewal_notice_days",
    "payment_terms_days",
    "liability_cap_usd",
]


def legal_number(n: int) -> str:
    return f"{to_words(n)} ({n})"


@dataclass
class Spec:
    doc_id: str
    trap: str
    supplier: str
    supplier_state: str
    effective: date
    term_months: int
    law: str
    auto_renewal: bool
    notice_days: int | None
    payment_days: int
    dispute_days: int
    annual_fees: int
    cap_usd: int
    extra: dict = field(default_factory=dict)


def make_spec(seed: int, index: int) -> Spec:
    rng = random.Random(seed * 1000 + index)
    trap = TRAPS[index % len(TRAPS)]
    effective = date(2026, 1, 1) + timedelta(days=rng.randrange(0, 330))
    term_months = rng.choice([12, 24, 36]) if trap != "term_in_years" else rng.choice([24, 36])
    annual_fees = rng.randrange(180, 900) * 1000
    cap_usd = rng.choice([250_000, 500_000, 750_000, 1_000_000])
    auto_renewal = trap != "no_auto_renewal"
    notice_days = rng.choice([30, 60, 90]) if auto_renewal else None
    payment_days = rng.choice([30, 45, 60])
    extra: dict = {}

    if trap == "cap_cross_reference":
        cap_usd = annual_fees
    elif trap == "cap_formula":
        extra["floor_usd"] = cap_usd
        cap_usd = max(cap_usd, annual_fees)
    elif trap == "amended_payment":
        extra["original_payment_days"] = payment_days
        payment_days = {30: 60, 45: 60, 60: 90}[payment_days]
    elif trap == "amended_notice":
        extra["original_notice_days"] = notice_days
        notice_days = {30: 60, 60: 90, 90: 120}[notice_days]
    elif trap == "two_amendments":
        extra["original_payment_days"] = payment_days
        extra["middle_payment_days"] = {30: 45, 45: 60, 60: 75}[payment_days]
        payment_days = extra["middle_payment_days"] + 15
    elif trap == "figure_conflict":
        # The words say one thing and the figure another; the label keeps the words,
        # but the case is a person's call.
        extra["figure_days"] = {30: 60, 45: 54, 60: 90}[payment_days]

    return Spec(
        doc_id=f"doc-{index + 1:02d}",
        trap=trap,
        supplier=SUPPLIERS[index % len(SUPPLIERS)],
        supplier_state=rng.choice(STATES),
        effective=effective,
        term_months=term_months,
        law=rng.choice(STATES),
        auto_renewal=auto_renewal,
        notice_days=notice_days,
        payment_days=payment_days,
        dispute_days=rng.choice([10, 15, 20]),
        annual_fees=annual_fees,
        cap_usd=cap_usd,
        extra=extra,
    )


def render(spec: Spec) -> str:
    t = spec.trap
    as_of = ordinal_date(spec.effective) if t == "longhand_date" else legal_date(spec.effective)

    if t == "term_in_years":
        years = spec.term_months // 12
        term = f"{legal_number(years)} years"
    else:
        term = f"{legal_number(spec.term_months)} months"

    if not spec.auto_renewal:
        renewal = (
            "This Agreement shall not renew automatically. Any renewal requires a written "
            "agreement signed by both parties."
        )
    else:
        notice_days = spec.extra.get("original_notice_days", spec.notice_days)
        notice = to_words(notice_days) if t == "notice_in_words" else legal_number(notice_days)
        renewal = (
            "This Agreement shall automatically renew for successive one (1) year periods "
            f"unless either party gives written notice of non-renewal at least {notice} days "
            "before the end of the then-current term."
        )

    paid_days = spec.extra.get("original_payment_days", spec.payment_days)
    payment = to_words(paid_days) if t == "payment_in_words" else legal_number(paid_days)
    if t == "figure_conflict":
        payment = f"{to_words(paid_days)} ({spec.extra['figure_days']})"

    if t == "cap_cross_reference":
        cap = (
            "Each party's total liability under this Agreement shall not exceed the Annual "
            "Fees paid or payable in the twelve (12) months before the event giving rise to "
            "the claim."
        )
    elif t == "cap_formula":
        cap = (
            "Each party's total liability under this Agreement shall not exceed the greater "
            f"of ${spec.extra['floor_usd']:,} and the Annual Fees paid or payable in the "
            "twelve (12) months before the event giving rise to the claim."
        )
    else:
        cap = (
            f"Each party's total liability under this Agreement shall not exceed ${spec.cap_usd:,}."
        )

    article = "an" if spec.supplier_state[0] in "AEIOU" else "a"
    lines = [
        "SUPPLY AGREEMENT",
        "",
        f'This Supply Agreement (the "Agreement") is entered into as of {as_of} (the '
        f'"Effective Date") by and between {spec.supplier}, {article} {spec.supplier_state} '
        f'corporation ("Supplier"), and {BUYER}, a Delaware corporation ("Buyer").',
        "",
        "1. DEFINITIONS",
        f'1.1 "Dispute Notice" means a written notice that Buyer delivers within '
        f"{legal_number(spec.dispute_days)} days of receipt of an invoice it disputes in "
        "good faith.",
        '1.2 "Products" means the goods listed in Schedule A, as updated by written order.',
        "",
        "2. TERM",
        f"2.1 This Agreement begins on the Effective Date and continues for an initial term "
        f'of {term} (the "Initial Term").',
        f"2.2 {renewal}",
        "",
        "3. PRICING AND FEES",
        f'3.1 Buyer shall pay Supplier annual fees of ${spec.annual_fees:,} (the "Annual '
        'Fees"), invoiced monthly in arrears.',
        "3.2 Prices are fixed for the Initial Term except as set out in Schedule A.",
        "",
        "4. PAYMENT",
        "4.1 Supplier shall invoice Buyer monthly for Products delivered.",
        f"4.2 Buyer shall pay each undisputed invoice within {payment} days of receipt.",
        "",
        "5. LIMITATION OF LIABILITY",
        f"5.1 {cap}",
        "5.2 Neither party is liable for indirect or consequential damages.",
        "",
        "6. GOVERNING LAW",
        f"6.1 This Agreement is governed by the laws of the State of {spec.law}.",
        "",
        "7. GENERAL",
        "7.1 Notices must be in writing and are effective within five (5) business days of "
        "dispatch by courier.",
        "7.2 This Agreement is the entire agreement between the parties.",
    ]

    if t == "two_amendments":
        first = legal_number(spec.extra["original_payment_days"]) + " days"
        middle = legal_number(spec.extra["middle_payment_days"]) + " days"
        final = legal_number(spec.payment_days) + " days"
        lines += [
            "",
            "AMENDMENT NO. 1",
            f"A1.1 Effective {legal_date(spec.effective + timedelta(days=90))}, the parties "
            "amend the Agreement as follows.",
            f'A1.2 Section 4.2 is amended by replacing "{first}" with "{middle}".',
            "",
            "AMENDMENT NO. 2",
            f"A2.1 Effective {legal_date(spec.effective + timedelta(days=200))}, the parties "
            "amend the Agreement as follows.",
            f'A2.2 Section 4.2 is amended by replacing "{middle}" with "{final}".',
        ]

    if t in ("amended_payment", "amended_notice"):
        amend_on = legal_date(spec.effective + timedelta(days=120))
        if t == "amended_payment":
            section = "4.2"
            old = legal_number(spec.extra["original_payment_days"]) + " days"
            new = legal_number(spec.payment_days) + " days"
        else:
            section = "2.2"
            old = legal_number(spec.extra["original_notice_days"]) + " days"
            new = legal_number(spec.notice_days) + " days"
        lines += [
            "",
            "AMENDMENT NO. 1",
            f"A1.1 Effective {amend_on}, the parties amend the Agreement as follows.",
            f'A1.2 Section {section} is amended by replacing "{old}" with "{new}".',
            "A1.3 All other terms of the Agreement remain in force.",
        ]

    lines += [
        "",
        "SIGNATURES",
        f"{spec.supplier}  By: ____________  Title: Chief Executive Officer",
        f"{BUYER}  By: ____________  Title: Director of Procurement",
        "",
    ]
    return "\n".join(_paginate(lines, t))


def _paginate(lines: list[str], trap: str) -> list[str]:
    """Apply what a paginated or scanned file does to the text, for the page traps."""
    if trap not in ("split_clause", "scanned_page", "unreadable_page"):
        return lines
    start = lines.index("4. PAYMENT")
    end = lines.index("6. GOVERNING LAW")
    head, page2, tail = lines[:start], lines[start:end], lines[end:]
    if trap == "split_clause":
        i = next(n for n, ln in enumerate(page2) if ln.startswith("4.2 "))
        clause = page2[i]
        cut = clause.index(" within ") + len(" within")
        page2[i : i + 1] = [clause[:cut], "", "Page 1 of 2", "", clause[cut + 1 :]]
        return head + page2 + tail
    if trap == "scanned_page":
        marker = "[Page 2: scanned image, text from OCR]"
        page2 = [_ocr(ln) for ln in page2]
        return head + [marker, ""] + page2 + ["[Page 3: text layer]", ""] + tail
    marker = "[Page 2: rotated scan, no text layer]"
    return head + [marker, ""] + tail


def _ocr(line: str) -> str:
    """OCR misreads digits inside figures and amounts; words and clause numbers survive."""

    def fix(m: re.Match) -> str:
        return m.group(0).translate(OCR)

    return re.sub(r"\(\d+\)|\$[\d,]+", fix, line)


def label(spec: Spec) -> dict:
    return {
        "doc_id": spec.doc_id,
        "doc_type": "supply_agreement",
        "trap": spec.trap,
        "fields": {
            "supplier": spec.supplier,
            "effective_date": spec.effective.isoformat(),
            "initial_term_months": spec.term_months,
            "governing_law": spec.law,
            "auto_renewal": spec.auto_renewal,
            "renewal_notice_days": spec.notice_days,
            "payment_terms_days": spec.payment_days,
            "liability_cap_usd": spec.cap_usd,
        },
        "expect_review": EXPECT_REVIEW.get(spec.trap, []),
    }


def generate(out_dir: Path, seed: int = 7, count: int = 25) -> list[Path]:
    """Write doc-NN.txt and doc-NN.label.json pairs. Same seed, same bytes."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for i in range(count):
        spec = make_spec(seed, i)
        doc = out_dir / f"{spec.doc_id}.txt"
        doc.write_text(render(spec), encoding="utf-8")
        (out_dir / f"{spec.doc_id}.label.json").write_text(
            json.dumps(label(spec), indent=2) + "\n", encoding="utf-8"
        )
        written.append(doc)
    return written
