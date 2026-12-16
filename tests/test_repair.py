from extractlab.repair import coerce, parse_json
from extractlab.schema import INVOICE_SCHEMA


def test_clean_json_needs_no_repair():
    value, repairs, issues = parse_json('{"a": 1}')
    assert value == {"a": 1} and repairs == [] and issues == []


def test_fence_prose_and_trailing_comma():
    raw = 'Sure! Here you go:\n```json\n{"a": 1, "b": [1, 2,],}\n```\nAnything else?'
    value, repairs, issues = parse_json(raw)
    assert value == {"a": 1, "b": [1, 2]} and not issues
    assert "removed markdown code fence" in repairs and "removed trailing comma" in repairs


def test_python_style_dict():
    value, repairs, issues = parse_json("{'a': None, 'b': True}")
    assert value == {"a": None, "b": True} and not issues


def test_strict_mode_does_not_repair():
    value, repairs, issues = parse_json('```json\n{"a": 1}\n```', repair=False)
    assert value is None and issues[0].code == "parse_error"


def test_garbage_is_a_parse_error():
    value, repairs, issues = parse_json("I could not find an invoice.")
    assert value is None and issues[0].code == "parse_error"


def test_coerce_is_lossless_reformatting():
    record = {"total": "$1,188.00", "tax": "88,00 EUR", "line_item_count": "4 items",
              "invoice_date": "March 3, 2026", "currency": "€", "customer_email": " ", "notes": "x"}
    out, repairs = coerce(record, INVOICE_SCHEMA)
    assert out == {"total": 1188.0, "tax": 88.0, "line_item_count": 4, "invoice_date": "2026-03-03",
                   "currency": "EUR", "customer_email": None}
    assert "dropped unknown field notes" in repairs


def test_coerce_never_invents_values():
    out, _ = coerce({"total": "about a thousand", "currency": "dollars"}, INVOICE_SCHEMA)
    assert out == {"total": "about a thousand", "currency": "dollars"}  # left for validation to flag
