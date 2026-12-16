"""Runs every extractor two ways and shows which check catches each mistake.

strict:  raw output straight into validation (no repair, no retry)
full:    repair + validation + grounding + one retry with feedback
"""

from __future__ import annotations

from dataclasses import dataclass

from .broken import BROKEN
from .data import Doc
from .extractors import LLMExtractor, RuleExtractor, fake_llm
from .scoring import Report, evaluate


@dataclass
class Row:
    name: str
    story: str
    strict: Report
    full: Report
    caught_by: set[str]
    fixed: bool


def all_extractors() -> list:
    return [RuleExtractor(), LLMExtractor(fake_llm, name="llm_fake"), *BROKEN]


def caught_by(strict: Report, full: Report, baseline: Report) -> set[str]:
    codes = set(strict.issue_counts)
    if full.field_accuracy < baseline.field_accuracy - 0.005:
        codes.add("accuracy")
    return codes


def build(docs: list[Doc]) -> list[Row]:
    baseline = evaluate(RuleExtractor(), docs)
    rows = []
    for ex in all_extractors():
        strict = evaluate(ex, docs, repair=False, max_retries=0)
        full = evaluate(ex, docs)
        codes = caught_by(strict, full, baseline)
        fixed = full.valid_rate == 1.0 and full.field_accuracy >= baseline.field_accuracy - 0.005
        story = getattr(ex, "story", "") or {
            "rule": "Reference: regex and keyword rules.",
            "llm_fake": "Offline LLM stand-in: code fence and a forgotten field on the first try.",
        }.get(ex.name, "")
        rows.append(Row(ex.name, story, strict, full, codes, fixed))
    return rows


def format_rows(rows: list[Row]) -> str:
    head = f"{'extractor':<22}{'valid raw':>10}{'valid after':>13}{'field acc':>11}  caught by"
    out = [head, "-" * (len(head) + 30)]
    for r in rows:
        caught = ", ".join(sorted(r.caught_by)) or "-"
        if r.caught_by and r.fixed:
            caught += "  -> fixed by repair/retry"
        out.append(f"{r.name:<22}{r.strict.valid_rate:>10.0%}{r.full.valid_rate:>13.0%}"
                   f"{r.full.field_accuracy:>11.1%}  {caught}")
    out.append("")
    out += [f"{r.name}: {r.story}" for r in rows]
    return "\n".join(out)
