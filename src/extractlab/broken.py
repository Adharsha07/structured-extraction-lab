"""Deliberately broken extractors. Each copies a real failure mode, and the gallery shows which
check catches it. The last one is the important lesson: valid, grounded, and still wrong, so
only scoring against labeled answers catches it."""

from __future__ import annotations

import json
from datetime import date, timedelta

from .data import slug
from .extractors import RuleExtractor


class _Broken(RuleExtractor):
    name = "broken"
    story = ""

    def extract(self, text: str):  # type: ignore[override]
        return self.corrupt(super().extract(text), text)

    def corrupt(self, record: dict, text: str):
        raise NotImplementedError


class ProseWrapper(_Broken):
    name = "prose_wrapper"
    story = "Chatty model: wraps the JSON in prose and a code fence, with a trailing comma."

    def corrupt(self, record, text):
        body = json.dumps(record, indent=2)[:-2] + ",\n}"
        return f"Sure! Here is the extracted data:\n```json\n{body}\n```\nLet me know if you need anything else."


class StringlyTyped(_Broken):
    name = "stringly_typed"
    story = "Copies values as printed: '$1,188.00' and '4 items' instead of numbers."

    def corrupt(self, record, text):
        if record.get("total") is not None:
            record["total"] = f"${record['total']:,.2f}"
        if record.get("tax") is not None:
            record["tax"] = f"{record['tax']:,.2f} {record.get('currency') or ''}".strip()
        record["line_item_count"] = f"{record['line_item_count']} items"
        return record


class DropsInvoiceNumber(_Broken):
    name = "drops_invoice_number"
    story = "Skips a required field."

    def corrupt(self, record, text):
        record.pop("invoice_number", None)
        return record


class SwappedDates(_Broken):
    name = "swapped_dates"
    story = "Mixes up issue date and due date."

    def corrupt(self, record, text):
        if record.get("due_date"):
            record["invoice_date"], record["due_date"] = record["due_date"], record["invoice_date"]
        return record


class Hallucinator(_Broken):
    name = "hallucinator"
    story = "Fills gaps with plausible guesses: a made-up customer email and due date."

    def corrupt(self, record, text):
        if not record.get("customer_email"):
            record["customer_email"] = f"accounts.payable@{slug(record.get('vendor') or 'vendor')}.example"
        if not record.get("due_date") and record.get("invoice_date"):
            record["due_date"] = (date.fromisoformat(record["invoice_date"]) + timedelta(days=30)).isoformat()
        return record


class TaxAsTotal(_Broken):
    name = "tax_as_total"
    story = "Picks the wrong number: reports the tax line as the total. Valid and in the text, just wrong."

    def corrupt(self, record, text):
        if record.get("tax") is not None:
            record["total"] = record["tax"]
        return record


BROKEN = [ProseWrapper(), StringlyTyped(), DropsInvoiceNumber(), SwappedDates(), Hallucinator(), TaxAsTotal()]

# What should catch each one. "accuracy" means only scoring against labeled answers sees it.
EXPECTED = {
    "prose_wrapper": {"parse_error"},
    "stringly_typed": {"wrong_type"},
    "drops_invoice_number": {"missing_required"},
    "swapped_dates": {"cross_field"},
    "hallucinator": {"not_grounded"},
    "tax_as_total": {"accuracy"},
}
