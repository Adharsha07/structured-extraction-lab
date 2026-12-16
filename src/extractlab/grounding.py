"""Grounding: is each extracted value actually in the document?

A model can return a perfectly valid email address that appears nowhere in the source. Schema
checks can't see that; this check can. It compares loosely (case, spaces and punctuation
ignored; dates and amounts compared after parsing), so reformatting is fine but inventing isn't.
"""

from __future__ import annotations

import re

from .extractors import amounts_in
from .parsing import DATE_RE, loose, parse_date
from .schema import Issue, Schema


def grounding_issues(record: dict, text: str, schema: Schema) -> list[Issue]:
    issues = []
    flat = loose(text)
    amounts = amounts_in(text)
    dates = {parse_date(m[1]) for m in DATE_RE.finditer(text)}
    for f in schema.fields:
        v = record.get(f.name)
        if v is None:
            continue
        if f.type == "date" and isinstance(v, str):
            found = parse_date(v) in dates
        elif f.type == "number" and isinstance(v, (int, float)) and not isinstance(v, bool):
            found = any(abs(a - v) < 0.005 for a in amounts)
        elif f.type == "integer" and isinstance(v, int) and not isinstance(v, bool):
            found = re.search(rf"(?<!\d){v}(?!\d)", text) is not None
        elif f.type == "string" and isinstance(v, str):
            # enum values like currency are often written as a symbol, so skip them here
            found = True if f.enum else (loose(v) != "" and loose(v) in flat)
        else:
            continue
        if not found:
            issues.append(Issue(f.name, "not_grounded", f"{v!r} does not appear in the document"))
    return issues
