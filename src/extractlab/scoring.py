"""Score extractors against labeled documents: per-field accuracy plus how often output was valid."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .data import Doc
from .pipeline import Result, run
from .schema import INVOICE_SCHEMA, Schema


def same(pred: Any, truth: Any) -> bool:
    """Field match: None==None, numbers within half a cent, strings ignoring case and extra spaces."""
    if pred is None or truth is None:
        return pred is None and truth is None
    if isinstance(truth, (int, float)) and isinstance(pred, (int, float)) and not isinstance(pred, bool):
        return abs(pred - truth) < 0.005
    if isinstance(truth, str) and isinstance(pred, str):
        return " ".join(pred.split()).casefold() == " ".join(truth.split()).casefold()
    return False


@dataclass
class Report:
    extractor: str
    n: int
    per_field: dict[str, float]
    field_accuracy: float
    exact_match: float
    valid_rate: float
    repaired_rate: float
    retried_rate: float
    issue_counts: Counter = field(default_factory=Counter)
    results: list[tuple[Doc, Result]] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            "extractor": self.extractor, "documents": self.n,
            "field_accuracy": round(self.field_accuracy, 4), "exact_match": round(self.exact_match, 4),
            "valid_rate": round(self.valid_rate, 4), "repaired_rate": round(self.repaired_rate, 4),
            "retried_rate": round(self.retried_rate, 4),
            "per_field": {k: round(v, 4) for k, v in self.per_field.items()},
            "issue_counts": dict(sorted(self.issue_counts.items())),
        }


def evaluate(extractor: Any, docs: list[Doc], schema: Schema = INVOICE_SCHEMA, **opts: Any) -> Report:
    hits: Counter = Counter()
    issue_counts: Counter = Counter()
    exact = valid = repaired = retried = 0
    results = []
    for doc in docs:
        res = run(extractor, doc.text, schema, **opts)
        results.append((doc, res))
        row = {name: same(res.record.get(name), doc.truth.get(name)) for name in schema.names}
        hits.update(k for k, ok in row.items() if ok)
        exact += all(row.values())
        valid += res.valid
        repaired += res.repaired
        retried += res.retried
        issue_counts.update(i.code for i in res.issues)
    n = max(len(docs), 1)
    per_field = {name: hits[name] / n for name in schema.names}
    return Report(
        extractor=getattr(extractor, "name", type(extractor).__name__), n=len(docs), per_field=per_field,
        field_accuracy=sum(per_field.values()) / len(per_field), exact_match=exact / n, valid_rate=valid / n,
        repaired_rate=repaired / n, retried_rate=retried / n, issue_counts=issue_counts, results=results,
    )


def format_report(r: Report) -> str:
    lines = [
        f"extractor: {r.extractor}   documents: {r.n}",
        f"field accuracy {r.field_accuracy:.1%} | whole record right {r.exact_match:.1%} | "
        f"valid {r.valid_rate:.1%} | needed repair {r.repaired_rate:.1%} | needed retry {r.retried_rate:.1%}",
        "",
        "per-field accuracy:",
    ]
    lines += [f"  {name:<16} {acc:6.1%}" for name, acc in r.per_field.items()]
    if r.issue_counts:
        lines += ["", "issues left after repair/retry:"]
        lines += [f"  {code:<17} {count}" for code, count in sorted(r.issue_counts.items())]
    misses = [(d, res) for d, res in r.results if res.issues][:3]
    for doc, res in misses:
        lines += ["", f"example {doc.id} ({doc.template}):"] + [f"  - {i}" for i in res.issues[:4]]
    return "\n".join(lines)
