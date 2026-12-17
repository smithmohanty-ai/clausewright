from datetime import date

import pytest

from clausewright.words import from_words, ordinal_date, parse_month_date, to_words


@pytest.mark.parametrize("n", [0, 5, 12, 30, 45, 99, 100, 120, 365])
def test_words_round_trip(n):
    assert from_words(to_words(n)) == n


def test_hyphenated_words():
    assert to_words(45) == "forty-five"
    assert from_words("one hundred twenty") == 120


def test_unknown_word_is_none():
    assert from_words("several") is None


def test_dates():
    assert parse_month_date("March 3, 2026") == date(2026, 3, 3)
    assert parse_month_date("Smarch 3, 2026") is None
    assert ordinal_date(date(2026, 3, 3)) == "the 3rd day of March, 2026"
    assert ordinal_date(date(2026, 3, 11)) == "the 11th day of March, 2026"
