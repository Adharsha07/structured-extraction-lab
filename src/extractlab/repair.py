"""Repair: fix the shape of an extractor's output without changing what it says.

Repair is allowed to reformat ('$1,188.00' -> 1188.0, '03/04/2026' -> '2026-03-04', strip a
markdown fence, drop a trailing comma). It is never allowed to invent a value. Anything it
can't fix safely is left for validation to report, and maybe for a retry.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .parsing import parse_amount, parse_currency, parse_date
from .schema import Issue, Schema


def parse_json(raw: str, repair: bool = True) -> tuple[Any, list[str], list[Issue]]:
    """Return (value, repairs made, issues). With repair=False this is a plain json.loads."""
    try:
        return json.loads(raw), [], []
    except json.JSONDecodeError as e:
        if not repair:
            return None, [], [Issue("$", "parse_error", f"not valid JSON: {e.msg}")]
    repairs, text = [], raw.strip()
    if "```" in text:
        text = re.sub(r"```(?:json)?", "", text)
        repairs.append("removed markdown code fence")
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None, repairs, [Issue("$", "parse_error", "no JSON object found in the output")]
    if text[:start].strip() or text[end + 1:].strip():
        repairs.append("removed text around the JSON object")
    text = text[start:end + 1]
    for pattern, replacement, note in (
        (r",\s*([}\]])", r"\1", "removed trailing comma"),
        (r"\bNone\b", "null", "replaced Python None with null"),
        (r"\bTrue\b", "true", "replaced Python True with true"),
        (r"\bFalse\b", "false", "replaced Python False with false"),
    ):
        new = re.sub(pattern, replacement, text)
        if new != text:
            repairs.append(note)
            text = new
    try:
        return json.loads(text), repairs, []
    except json.JSONDecodeError:
        pass
    swapped = re.sub(r"'([^'\n]*)'", r'"\1"', text)
    try:
        value = json.loads(swapped)
        repairs.append("replaced single quotes with double quotes")
        return value, repairs, []
    except json.JSONDecodeError as e:
        return None, repairs, [Issue("$", "parse_error", f"not valid JSON even after repair: {e.msg}")]


def coerce(record: dict, schema: Schema) -> tuple[dict, list[str]]:
    """Convert values to the schema's types where that's lossless. Returns (new record, repairs made)."""
    out, repairs = {}, []
    for key, value in record.items():
        if key not in schema.names:
            repairs.append(f"dropped unknown field {key}")
            continue
        f = schema.field(key)
        new = value
        if isinstance(value, str):
            new = value.strip()
            if new == "" or new.lower() in ("null", "none", "n/a"):
                new = None
            elif f.type == "number" and re.fullmatch(r"[^\d]{0,4}\d[\d.,]*\s*[A-Za-z]{0,3}", new):
                new = parse_amount(new)
            elif f.type == "integer" and (m := re.fullmatch(r"(\d+)(?:\s+\w+)?", new)):
                new = int(m[1])
            elif f.type == "date" and (d := parse_date(new)):
                new = d.isoformat()
            elif f.enum:
                code = parse_currency(new) if set(f.enum) <= {"USD", "EUR", "GBP"} else None
                new = code or new
        elif f.type == "integer" and isinstance(value, float) and value.is_integer():
            new = int(value)
        if new != value or type(new) is not type(value):
            repairs.append(f"{key}: {value!r} -> {new!r}")
        out[key] = new
    return out, repairs
