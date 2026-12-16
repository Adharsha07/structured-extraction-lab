"""Extractors turn document text into a record. Anything with `name` and `extract(text)` works.

`extract` may return a dict or a raw string (what an LLM hands back). An extractor can also
offer `retry(text, issues)`: the pipeline calls it with the list of problems from validation,
the same way you'd send an LLM its mistakes and ask it to try again.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Protocol

from .parsing import DATE_RE, NUM_RE, parse_amount, parse_currency, parse_date
from .schema import EMAIL_PATTERN, INVOICE_SCHEMA, Issue, Schema


class Extractor(Protocol):
    name: str

    def extract(self, text: str) -> dict | str: ...


_AMOUNT = r"(?:USD|EUR|GBP|[$€£])?\s*(\d[\d.,]*\d|\d)"
DUE_WORDS = ("due", "pay by", "payable")


class RuleExtractor:
    """Regex and keyword rules. Needs no API key, is fast and explainable, but brittle on new layouts."""

    name = "rule"

    def extract(self, text: str) -> dict:
        return {
            "invoice_number": self._invoice_number(text),
            "vendor": self._vendor(text),
            **self._dates(text),
            "currency": self._currency(text),
            "total": self._money(text, r"\b(?:t[o0]tal(?:\s+due)?|amount\s+due(?:\s+is)?)\b"),
            "tax": self._money(text, r"\b(?:tax|vat)\b(?:\s+of)?"),
            "customer_email": self._email(text),
            "line_item_count": self._count(text),
        }

    @staticmethod
    def _invoice_number(text: str) -> str | None:
        m = re.search(r"\bINV[\s\-#:]*(\d{5})\b", text, re.I)
        return f"INV-{m[1]}" if m else None

    @staticmethod
    def _vendor(text: str) -> str | None:
        for pat in (r"^Subject:.*?\bfrom\s+(.+?)\s*$", r"^(?:Supplier|Vendor)\s*:\s*([^|\n]+?)\s*(?:\||$)",
                    r"^\*+\s*(.+?)\s*\*+\s*$"):
            if m := re.search(pat, text, re.I | re.M):
                return m[1]
        first = next((ln.strip() for ln in text.splitlines() if ln.strip()), None)
        return first

    @staticmethod
    def _dates(text: str) -> dict:
        found, prev_end = [], 0
        for m in DATE_RE.finditer(text):
            window = text[max(prev_end, m.start() - 30):m.start()].lower()
            found.append((any(w in window for w in DUE_WORDS), parse_date(m[1])))
            prev_end = m.end()
        inv = next((d for is_due, d in found if not is_due and d), None)
        due = next((d for is_due, d in found if is_due and d), None)
        return {"invoice_date": inv.isoformat() if inv else None, "due_date": due.isoformat() if due else None}

    @staticmethod
    def _currency(text: str) -> str | None:
        if m := re.search(r"\b(USD|EUR|GBP)\b", text):
            return m[1]
        return parse_currency(text)

    @staticmethod
    def _money(text: str, label: str) -> float | None:
        m = re.search(label + r"\s*[:\-]?\s*" + _AMOUNT, text, re.I)
        return parse_amount(m[1]) if m else None

    @staticmethod
    def _email(text: str) -> str | None:
        m = re.search(rf"(?:\b(?:bill(?:ed)?\s+to|sent\s+to|to)\s*:|\bcust)\s+({EMAIL_PATTERN})", text, re.I)
        return m[1].rstrip(".") if m else None

    @staticmethod
    def _count(text: str) -> int | None:
        for pat in (r"\b(?:line\s+items|qty\s+lines|positions)\s*:\s*(\d+)", r"\b(\d+)\s+(?:line\s+)?items?\b"):
            if m := re.search(pat, text, re.I):
                return int(m[1])
        return None


class LLMExtractor:
    """Plug any LLM in here: `complete` is a function from prompt text to the model's reply text.

    Wrap your provider's client in a one-line function and pass it in. The prompt asks for JSON only,
    tells the model to use null instead of guessing, and on retry lists the validator's complaints.
    """

    name = "llm"

    def __init__(self, complete: Callable[[str], str], schema: Schema = INVOICE_SCHEMA, name: str = "llm"):
        self.complete = complete
        self.schema = schema
        self.name = name

    def build_prompt(self, text: str, feedback: list[Issue] | None = None) -> str:
        parts = [
            f"Extract one {self.schema.name} record from the document as a JSON object.",
            "Return JSON only, with no prose. Use null for a field the document doesn't state. Never guess.",
            "Fields:", self.schema.describe(), "<document>", text, "</document>",
        ]
        if feedback:
            parts += ["Problems with your previous answer:", *(f"- {i}" for i in feedback),
                      "Return the corrected JSON object."]
        return "\n".join(parts)

    def extract(self, text: str) -> str:
        return self.complete(self.build_prompt(text))

    def retry(self, text: str, issues: list[Issue]) -> str:
        return self.complete(self.build_prompt(text, issues))


def fake_llm(prompt: str) -> str:
    """An offline stand-in for a model, with two habits real models have on a first try:
    it wraps the JSON in a markdown code fence, and it forgets a field (currency).
    When the prompt lists that problem, it puts the field back. Swap in a real model for live runs."""
    doc = prompt.split("<document>\n", 1)[1].split("\n</document>", 1)[0]
    record: dict[str, Any] = RuleExtractor().extract(doc)
    if "Problems with your previous answer" not in prompt:
        record.pop("currency")
        return "```json\n" + json.dumps(record, indent=2) + "\n```"
    return json.dumps(record)


def amounts_in(text: str) -> list[float]:
    return [a for a in (parse_amount(t) for t in NUM_RE.findall(text)) if a is not None]
