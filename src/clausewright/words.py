"""Numbers and dates as contracts write them: "forty-five (45)", "the 3rd day of March, 2026"."""

from __future__ import annotations

import re
from datetime import date

ONES = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
TENS = [
    "",
    "",
    "twenty",
    "thirty",
    "forty",
    "fifty",
    "sixty",
    "seventy",
    "eighty",
    "ninety",
]

MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def to_words(n: int) -> str:
    """0..999 as lower-case words, hyphenated the way contracts write them."""
    if not 0 <= n < 1000:
        raise ValueError(f"out of range: {n}")
    if n < 20:
        return ONES[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        return TENS[tens] + (f"-{ONES[ones]}" if ones else "")
    hundreds, rest = divmod(n, 100)
    head = f"{ONES[hundreds]} hundred"
    return head if rest == 0 else f"{head} {to_words(rest)}"


_WORD_VALUES = {w: i for i, w in enumerate(ONES)} | {w: i * 10 for i, w in enumerate(TENS) if w}

# A run of number words, such as "one hundred twenty", "one hundred and twenty" or "forty-five".
_WORD = "(?:" + "|".join(sorted(_WORD_VALUES, key=len, reverse=True)) + "|hundred)"
NUMBER_WORDS = r"(?:" + _WORD + r"(?:[\s-]+(?:and\s+)?" + _WORD + r")*)"


def from_words(text: str) -> int | None:
    """Parse number words ("forty-five", "one hundred twenty") into an int, or None."""
    total = 0
    seen = False
    for token in re.split(r"[\s-]+", text.strip().lower()):
        if not token or token == "and":
            continue
        if token == "hundred":
            total = (total or 1) * 100
        elif token in _WORD_VALUES:
            total += _WORD_VALUES[token]
        else:
            return None
        seen = True
    return total if seen else None


def legal_date(d: date) -> str:
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def ordinal(n: int) -> str:
    suffix = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def ordinal_date(d: date) -> str:
    return f"the {ordinal(d.day)} day of {MONTHS[d.month - 1]}, {d.year}"


def parse_month_date(text: str) -> date | None:
    m = re.fullmatch(r"([A-Z][a-z]+) (\d{1,2}), (\d{4})", text.strip())
    if not m or m.group(1) not in MONTHS:
        return None
    try:
        return date(int(m.group(3)), MONTHS.index(m.group(1)) + 1, int(m.group(2)))
    except ValueError:  # "February 30, 2026"
        return None
