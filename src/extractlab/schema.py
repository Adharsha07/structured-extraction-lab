"""A tiny schema language for extraction targets, and the validator that checks records against it.

The point of a schema here is the same as a contract between two teams: the extractor
(rule-based or an LLM) promises to hand back a record of a known shape, and the validator
refuses anything that breaks the promise before it reaches a database or a dashboard.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable

EMAIL_PATTERN = r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}"
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

TYPES = ("string", "number", "integer", "date")


@dataclass(frozen=True)
class Field:
    name: str
    type: str
    required: bool = True
    pattern: str | None = None
    enum: tuple[str, ...] | None = None
    min: float | None = None
    max: float | None = None
    description: str = ""

    def __post_init__(self) -> None:
        if self.type not in TYPES:
            raise ValueError(f"unknown field type {self.type!r}")


@dataclass(frozen=True)
class Rule:
    """A check that spans more than one field, e.g. 'due date is not before invoice date'."""

    name: str
    fields: tuple[str, ...]
    check: Callable[[dict], bool]
    message: str


@dataclass(frozen=True)
class Issue:
    field: str
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.field}: {self.code} - {self.message}"


@dataclass(frozen=True)
class Schema:
    name: str
    fields: tuple[Field, ...]
    rules: tuple[Rule, ...] = ()

    @property
    def names(self) -> list[str]:
        return [f.name for f in self.fields]

    def field(self, name: str) -> Field:
        for f in self.fields:
            if f.name == name:
                return f
        raise KeyError(name)

    def describe(self) -> str:
        """Plain-text field list, used in LLM prompts and in `extractlab schema`."""
        lines = []
        for f in self.fields:
            bits = [f.type, "required" if f.required else "optional (null if absent)"]
            if f.type == "date":
                bits.append("format YYYY-MM-DD")
            if f.pattern:
                bits.append(f"pattern {f.pattern}")
            if f.enum:
                bits.append("one of " + "/".join(f.enum))
            if f.min is not None or f.max is not None:
                bits.append(f"range {f.min}..{f.max}")
            lines.append(f"- {f.name}: {', '.join(bits)}. {f.description}".rstrip())
        for r in self.rules:
            lines.append(f"- rule {r.name}: {r.message}")
        return "\n".join(lines)

    def to_json_schema(self) -> dict:
        """Export as standard JSON Schema, e.g. to hand to an LLM's structured-output mode."""
        props: dict[str, dict] = {}
        for f in self.fields:
            base: dict[str, Any] = {
                "string": {"type": "string"},
                "number": {"type": "number"},
                "integer": {"type": "integer"},
                "date": {"type": "string", "format": "date"},
            }[f.type]
            if f.pattern:
                base["pattern"] = f"^{f.pattern}$"
            if f.enum:
                base["enum"] = list(f.enum)
            if f.min is not None:
                base["minimum"] = f.min
            if f.max is not None:
                base["maximum"] = f.max
            if f.description:
                base["description"] = f.description
            if not f.required:
                base = {"anyOf": [base, {"type": "null"}]}
            props[f.name] = base
        return {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": self.name,
            "type": "object",
            "properties": props,
            "required": [f.name for f in self.fields if f.required],
            "additionalProperties": False,
        }


def _type_ok(f: Field, value: Any) -> bool:
    if f.type == "string" or f.type == "date":
        return isinstance(value, str)
    if f.type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if f.type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return False


def validate(record: Any, schema: Schema) -> list[Issue]:
    """Return every way `record` breaks `schema`. An empty list means the record is valid."""
    if not isinstance(record, dict):
        return [Issue("$", "wrong_type", f"record must be a JSON object, got {type(record).__name__}")]

    issues: list[Issue] = []
    for key in record:
        if key not in schema.names:
            issues.append(Issue(key, "unknown_field", "field is not in the schema"))

    typed_ok: set[str] = set()
    for f in schema.fields:
        value = record.get(f.name)
        if value is None:
            if f.required:
                issues.append(Issue(f.name, "missing_required", "required field is missing or null"))
            continue
        if not _type_ok(f, value):
            issues.append(Issue(f.name, "wrong_type", f"expected {f.type}, got {type(value).__name__} {value!r}"))
            continue
        if f.type == "date":
            try:
                if not ISO_DATE.fullmatch(value):
                    raise ValueError
                date.fromisoformat(value)
            except ValueError:
                issues.append(Issue(f.name, "bad_format", f"{value!r} is not a YYYY-MM-DD date"))
                continue
        if f.pattern and not re.fullmatch(f.pattern, value):
            issues.append(Issue(f.name, "bad_format", f"{value!r} does not match {f.pattern}"))
            continue
        if f.enum and value not in f.enum:
            issues.append(Issue(f.name, "not_in_enum", f"{value!r} is not one of {', '.join(f.enum)}"))
            continue
        if (f.min is not None and value < f.min) or (f.max is not None and value > f.max):
            issues.append(Issue(f.name, "out_of_range", f"{value!r} is outside {f.min}..{f.max}"))
            continue
        typed_ok.add(f.name)

    for rule in schema.rules:
        if not all(name in typed_ok for name in rule.fields):
            continue  # can't judge a cross-field rule on fields that are missing or broken
        if not rule.check(record):
            issues.append(Issue(",".join(rule.fields), "cross_field", f"{rule.name}: {rule.message}"))
    return issues


INVOICE_SCHEMA = Schema(
    name="invoice",
    fields=(
        Field("invoice_number", "string", pattern=r"INV-\d{5}", description="Invoice id like INV-12345."),
        Field("vendor", "string", pattern=r"[^\n]{2,80}", description="Company that issued the invoice."),
        Field("invoice_date", "date", description="Date the invoice was issued."),
        Field("due_date", "date", required=False, description="Payment due date."),
        Field("currency", "string", enum=("USD", "EUR", "GBP"), description="ISO currency code."),
        Field("total", "number", min=0.01, max=1_000_000, description="Amount due including tax."),
        Field("tax", "number", required=False, min=0, max=1_000_000, description="Tax or VAT amount."),
        Field("customer_email", "string", required=False, pattern=EMAIL_PATTERN, description="Billed customer's email."),
        Field("line_item_count", "integer", min=1, max=50, description="Number of line items."),
    ),
    rules=(
        Rule("due_not_before_invoice", ("invoice_date", "due_date"),
             lambda r: r["due_date"] >= r["invoice_date"], "due_date must not be before invoice_date"),
        Rule("tax_not_above_total", ("tax", "total"),
             lambda r: r["tax"] <= r["total"], "tax must not be larger than total"),
    ),
)
