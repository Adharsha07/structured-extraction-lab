"""The extraction loop: extract -> repair -> validate -> ground-check -> retry with feedback."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .grounding import grounding_issues
from .repair import coerce, parse_json
from .schema import INVOICE_SCHEMA, Issue, Schema, validate


@dataclass
class Attempt:
    raw: Any
    record: dict
    repairs: list[str]
    issues: list[Issue]


@dataclass
class Result:
    record: dict
    issues: list[Issue]
    attempts: list[Attempt] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.issues

    @property
    def repaired(self) -> bool:
        return any(a.repairs for a in self.attempts)

    @property
    def retried(self) -> bool:
        return len(self.attempts) > 1


def check(raw: Any, text: str, schema: Schema = INVOICE_SCHEMA, repair: bool = True,
          ground: bool = True) -> Attempt:
    """Run one raw extractor output through repair, validation and grounding."""
    repairs: list[str] = []
    issues: list[Issue] = []
    value = raw
    if isinstance(raw, str):
        value, repairs, issues = parse_json(raw, repair=repair)
    if issues:
        return Attempt(raw, {}, repairs, issues)
    if repair and isinstance(value, dict):
        value, more = coerce(value, schema)
        repairs += more
    issues = validate(value, schema)
    record = value if isinstance(value, dict) else {}
    if ground and isinstance(value, dict):
        issues += grounding_issues(value, text, schema)
    return Attempt(raw, record, repairs, issues)


def run(extractor: Any, text: str, schema: Schema = INVOICE_SCHEMA, repair: bool = True,
        max_retries: int = 1, ground: bool = True) -> Result:
    attempts = [check(extractor.extract(text), text, schema, repair, ground)]
    while attempts[-1].issues and len(attempts) <= max_retries and hasattr(extractor, "retry"):
        attempts.append(check(extractor.retry(text, attempts[-1].issues), text, schema, repair, ground))
    last = attempts[-1]
    return Result(last.record, last.issues, attempts)
