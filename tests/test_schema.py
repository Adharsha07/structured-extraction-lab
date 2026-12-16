import pytest

from extractlab.schema import INVOICE_SCHEMA, Field, validate

GOOD = {
    "invoice_number": "INV-12345", "vendor": "Copperleaf Studio", "invoice_date": "2026-03-03",
    "due_date": "2026-04-02", "currency": "USD", "total": 1188.0, "tax": 88.0,
    "customer_email": "ap@acme-retail.example", "line_item_count": 4,
}


def codes(record):
    return {(i.field, i.code) for i in validate(record, INVOICE_SCHEMA)}


def test_good_record_is_valid():
    assert validate(GOOD, INVOICE_SCHEMA) == []


def test_optional_fields_may_be_null():
    assert validate({**GOOD, "due_date": None, "tax": None, "customer_email": None}, INVOICE_SCHEMA) == []


@pytest.mark.parametrize("change,expected", [
    ({"invoice_number": None}, ("invoice_number", "missing_required")),
    ({"total": "1188.00"}, ("total", "wrong_type")),
    ({"line_item_count": 4.0}, ("line_item_count", "wrong_type")),
    ({"line_item_count": True}, ("line_item_count", "wrong_type")),
    ({"invoice_number": "12345"}, ("invoice_number", "bad_format")),
    ({"invoice_date": "03/03/2026"}, ("invoice_date", "bad_format")),
    ({"invoice_date": "2026-02-30"}, ("invoice_date", "bad_format")),
    ({"customer_email": "not-an-email"}, ("customer_email", "bad_format")),
    ({"currency": "JPY"}, ("currency", "not_in_enum")),
    ({"total": -5.0}, ("total", "out_of_range")),
    ({"line_item_count": 0}, ("line_item_count", "out_of_range")),
    ({"due_date": "2026-01-01"}, ("invoice_date,due_date", "cross_field")),
    ({"tax": 2000.0}, ("tax,total", "cross_field")),
    ({"notes": "hi"}, ("notes", "unknown_field")),
])
def test_each_issue_code(change, expected):
    assert expected in codes({**GOOD, **change})


def test_cross_field_rule_skipped_when_field_broken():
    # a broken date is reported once, not again by the date-order rule
    assert codes({**GOOD, "due_date": "soon"}) == {("due_date", "bad_format")}


def test_non_object_record():
    assert codes(["not", "a", "dict"]) == {("$", "wrong_type")}


def test_json_schema_export():
    js = INVOICE_SCHEMA.to_json_schema()
    assert js["additionalProperties"] is False
    assert "invoice_number" in js["required"] and "tax" not in js["required"]
    assert js["properties"]["currency"]["enum"] == ["USD", "EUR", "GBP"]
    assert {"type": "null"} in js["properties"]["tax"]["anyOf"]


def test_describe_mentions_every_field():
    text = INVOICE_SCHEMA.describe()
    assert all(name in text for name in INVOICE_SCHEMA.names)


def test_unknown_type_rejected():
    with pytest.raises(ValueError):
        Field("x", "boolean")
