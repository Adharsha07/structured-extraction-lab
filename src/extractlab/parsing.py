"""Helpers that turn the many ways people write dates and money into one standard form."""

from __future__ import annotations

import re
from datetime import date

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"

DATE_RE = re.compile(
    rf"\b(\d{{4}}-\d{{2}}-\d{{2}}"
    rf"|\d{{1,2}}/\d{{1,2}}/\d{{4}}"
    rf"|{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}"
    rf"|\d{{1,2}}\s+{_MONTH}\s+\d{{4}})\b",
    re.IGNORECASE,
)
NUM_RE = re.compile(r"\d[\d.,]*\d|\d")
CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}
CURRENCY_CODES = ("USD", "EUR", "GBP")


def _month(word: str) -> int:
    return MONTHS.index(word[:3].lower()) + 1


def parse_date(s: str) -> date | None:
    """Parse ISO, US (MM/DD/YYYY), 'March 3, 2026' and '3 Mar 2026'. Returns None if it can't."""
    s = s.strip()
    try:
        if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s):
            return date(int(m[1]), int(m[2]), int(m[3]))
        if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s):
            return date(int(m[3]), int(m[1]), int(m[2]))  # US order; see README on ambiguity
        if m := re.fullmatch(r"([A-Za-z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", s):
            return date(int(m[3]), _month(m[1]), int(m[2]))
        if m := re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\.?\s+(\d{4})", s):
            return date(int(m[3]), _month(m[2]), int(m[1]))
    except ValueError:
        return None
    return None


def parse_amount(s: str) -> float | None:
    """Parse '1,234.50', '1.234,50', '$88', '88,00 EUR'. Returns None if there's no number."""
    s = re.sub(r"[^\d.,\-]", "", s)
    if not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):  # European: 1.234,50
            s = s.replace(".", "").replace(",", ".")
        else:  # US: 1,234.50
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if (s.count(",") == 1 and re.search(r",\d{2}$", s)) else s.replace(",", "")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def parse_currency(s: str) -> str | None:
    """Map 'usd', '$', 'EUR', '€' to an ISO code."""
    t = s.strip()
    if t.upper() in CURRENCY_CODES:
        return t.upper()
    for sym, code in CURRENCY_SYMBOLS.items():
        if sym in t:
            return code
    return None


def loose(s: str) -> str:
    """Lowercase and drop everything but letters and digits, so 'INV 12345' matches 'INV-12345'."""
    return re.sub(r"[^0-9a-z]", "", s.casefold())
