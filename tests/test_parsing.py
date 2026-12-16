from datetime import date

import pytest

from extractlab.parsing import loose, parse_amount, parse_currency, parse_date


@pytest.mark.parametrize("text,expected", [
    ("1,188.00", 1188.0), ("1.188,00", 1188.0), ("$88", 88.0), ("88,00 EUR", 88.0),
    ("1188.40", 1188.4), ("1,188", 1188.0), ("£12,345,678.90", 12345678.9), ("abc", None),
])
def test_parse_amount(text, expected):
    assert parse_amount(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("2026-03-03", date(2026, 3, 3)), ("03/04/2026", date(2026, 3, 4)),
    ("March 3, 2026", date(2026, 3, 3)), ("Mar 3rd 2026", date(2026, 3, 3)),
    ("3 Mar 2026", date(2026, 3, 3)), ("2026-02-30", None), ("soon", None),
])
def test_parse_date(text, expected):
    assert parse_date(text) == expected


def test_parse_currency():
    assert parse_currency("usd") == "USD"
    assert parse_currency("€") == "EUR"
    assert parse_currency("£12") == "GBP"
    assert parse_currency("yen") is None


def test_loose():
    assert loose("INV 12345") == loose("inv-12345") == "inv12345"
