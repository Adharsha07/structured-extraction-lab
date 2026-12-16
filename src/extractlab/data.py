"""Generates fictional, messy invoice documents together with the correct answer for each.

Every company, address and email here is made up (all emails use the reserved .example
domain). Four document styles cycle so the test set has the variety real inboxes have:
a formal PDF-like invoice, a billing email, a noisy till receipt, and a supplier-portal export
with European number formats.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

VENDORS = [
    "Northwind Paper Co.", "Bluefin Logistics LLC", "Copperleaf Studio", "Harbor & Pine Supply",
    "Quillfeather Consulting", "Redstone Analytics", "Maple Grove Catering", "Ironbark Tools Inc.",
]
CUSTOMER_EMAILS = [
    "ap@acme-retail.example", "invoices@brightwater.example", "finance@lumen-health.example",
    "payables@orchid-labs.example", "billing.team@tallgrass.example", "accounts@kestrel-media.example",
]
SYMBOL = {"USD": "$", "EUR": "€", "GBP": "£"}
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December"]
TEMPLATES = ("formal", "email", "receipt", "portal")


@dataclass
class Doc:
    id: str
    template: str
    text: str
    truth: dict

    def to_json(self) -> dict:
        return {"id": self.id, "template": self.template, "text": self.text, "truth": self.truth}

    @classmethod
    def from_json(cls, d: dict) -> "Doc":
        return cls(d["id"], d["template"], d["text"], d["truth"])


def slug(vendor: str) -> str:
    return "".join(ch for ch in vendor.lower().split()[0] if ch.isalnum())


def fmt_amount(x: float, style: str) -> str:
    us = f"{x:,.2f}"
    if style == "us":
        return us
    if style == "eu":
        return us.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{x:.2f}"


def fmt_date(d: date, style: str) -> str:
    if style == "long":
        return f"{MONTH_NAMES[d.month - 1]} {d.day}, {d.year}"
    if style == "us":
        return f"{d.month:02d}/{d.day:02d}/{d.year}"
    if style == "eu":
        return f"{d.day} {MONTH_NAMES[d.month - 1][:3]} {d.year}"
    return d.isoformat()


def _formal(t: dict, rng: random.Random) -> str:
    sym, d = SYMBOL[t["currency"]], date.fromisoformat
    lines = [t["vendor"], f"{rng.randint(2, 980)} Harbor Way, Suite {rng.randint(1, 40)}", "", "INVOICE", "",
             f"Invoice No: {t['invoice_number']}", f"Invoice Date: {fmt_date(d(t['invoice_date']), 'long')}"]
    if t["due_date"]:
        lines.append(f"Due Date: {fmt_date(d(t['due_date']), 'long')}")
    if t["customer_email"]:
        lines.append(f"Bill To: {t['customer_email']}")
    lines += [f"Line items: {t['line_item_count']}", "", f"Subtotal: {sym}{fmt_amount(t['_subtotal'], 'us')}"]
    if t["tax"] is not None:
        lines.append(f"Tax: {sym}{fmt_amount(t['tax'], 'us')}")
    lines += [f"TOTAL DUE: {sym}{fmt_amount(t['total'], 'us')}", "", "Thank you for your business."]
    return "\n".join(lines)


def _email(t: dict, rng: random.Random) -> str:
    s, d = slug(t["vendor"]), date.fromisoformat
    to = t["customer_email"] or "Accounts Payable team"
    amount = f"The amount due is {t['currency']} {fmt_amount(t['total'], 'us')}"
    if t["tax"] is not None:
        amount += f" (incl. tax of {fmt_amount(t['tax'], 'us')})"
    lines = [f"From: {t['vendor']} Billing <billing@{s}.example>", f"To: {to}",
             f"Subject: Your invoice {t['invoice_number']} from {t['vendor']}", "", "Hi there,", "",
             f"Please find attached invoice #{t['invoice_number']} dated {fmt_date(d(t['invoice_date']), 'us')} "
             f"for {t['line_item_count']} items.", amount + "."]
    if t["due_date"]:
        lines.append(f"Please pay by {fmt_date(d(t['due_date']), 'us')}.")
    lines += ["", f"Questions? Just reply to billing@{s}.example.", "", "Thanks,", f"{t['vendor']} billing team"]
    return "\n".join(lines)


def _receipt(t: dict, rng: random.Random) -> str:
    sym = SYMBOL[t["currency"]]
    total_label = "T0TAL" if rng.random() < 0.35 else "TOTAL"  # OCR read the O as a zero
    lines = [f"*** {t['vendor'].upper()} ***", "-" * 24, f"inv# {t['invoice_number'].replace('-', ' ')}",
             f"dt   {t['invoice_date']}"]
    if t["due_date"]:
        lines.append(f"due  {t['due_date']}")
    if t["customer_email"]:
        lines.append(f"cust {t['customer_email']}")
    lines += [f"qty lines: {t['line_item_count']}", "-" * 24]
    if t["tax"] is not None:
        lines.append(f"tax      {fmt_amount(t['tax'], 'plain')}")
    lines += [f"{total_label}    {sym}{fmt_amount(t['total'], 'plain')}", "-" * 24, "  THANK YOU - KEEP THIS RECEIPT"]
    return "\n".join(lines)


def _portal(t: dict, rng: random.Random) -> str:
    cur, d = t["currency"], date.fromisoformat
    lines = [f"Supplier: {t['vendor']} | Ref: {t['invoice_number']} | Issued: {fmt_date(d(t['invoice_date']), 'eu')}"]
    if t["due_date"]:
        lines.append(f"Payment due: {fmt_date(d(t['due_date']), 'eu')}")
    if t["customer_email"]:
        lines.append(f"Billed to: {t['customer_email']}")
    lines.append(f"Positions: {t['line_item_count']}")
    money = [f"Net {fmt_amount(t['_subtotal'], 'eu')} {cur}"]
    if t["tax"] is not None:
        money.append(f"VAT {fmt_amount(t['tax'], 'eu')} {cur}")
    money.append(f"Total {fmt_amount(t['total'], 'eu')} {cur}")
    lines.append(" · ".join(money))
    return "\n".join(lines)


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _chat(t: dict, rng: random.Random) -> str:
    """Held-out style: a colleague's chat messages. The rules were never written for this layout."""
    d = date.fromisoformat(t["invoice_date"])
    who = rng.choice(["Dana", "Priya", "Sam", "Lee"])
    issued = f"{_ordinal(d.day)} of {MONTH_NAMES[d.month - 1]} {d.year}"
    money = f"{fmt_amount(t['total'], 'us')} {t['currency']} all in"
    if t["tax"] is not None:
        money += f", VAT was {fmt_amount(t['tax'], 'us')}"
    lines = [f"[10:42] {who}: hey, invoice from {t['vendor']} just came in",
             f"[10:42] {who}: it's {t['invoice_number']}, issued {issued}, {money}",
             f"[10:43] {who}: {t['line_item_count']} lines on it"]
    if t["due_date"]:
        lines.append(f"[10:43] {who}: they want it paid before {fmt_date(date.fromisoformat(t['due_date']), 'long')}")
    if t["customer_email"]:
        lines.append(f"[10:44] {who}: it's billed to our {t['customer_email']} inbox")
    return "\n".join(lines)


RENDER = {"formal": _formal, "email": _email, "receipt": _receipt, "portal": _portal, "chat": _chat}
HOLDOUT_TEMPLATES = ("chat",)


def _truth(rng: random.Random) -> dict:
    inv = date(2026, 1, 1) + timedelta(days=rng.randint(0, 330))
    due = inv + timedelta(days=rng.choice([14, 30, 45])) if rng.random() < 0.75 else None
    subtotal = round(rng.uniform(40, 9000), 2)
    rate = rng.choice([0.0, 0.05, 0.08, 0.1, 0.2])
    tax = round(subtotal * rate, 2) if rate and rng.random() < 0.85 else None
    return {
        "invoice_number": f"INV-{rng.randint(10000, 99999)}",
        "vendor": rng.choice(VENDORS),
        "invoice_date": inv.isoformat(),
        "due_date": due.isoformat() if due else None,
        "currency": rng.choice(["USD", "USD", "EUR", "GBP"]),
        "total": round(subtotal + (tax or 0), 2),
        "tax": tax,
        "customer_email": rng.choice(CUSTOMER_EMAILS) if rng.random() < 0.7 else None,
        "line_item_count": rng.randint(1, 12),
        "_subtotal": subtotal,
    }


def generate(n: int = 40, seed: int = 17, templates: tuple[str, ...] = TEMPLATES) -> list[Doc]:
    """Same n and seed always give the same documents, so results are reproducible."""
    rng = random.Random(seed)
    docs = []
    for i in range(n):
        t = _truth(rng)
        template = templates[i % len(templates)]
        text = RENDER[template](t, rng)
        t.pop("_subtotal")
        docs.append(Doc(f"doc-{i + 1:03d}", template, text, t))
    return docs


def generate_holdout(n: int = 12, seed: int = 99) -> list[Doc]:
    """Documents in a layout the rule extractor never saw, to show how brittle hand-written rules are."""
    return generate(n, seed, HOLDOUT_TEMPLATES)


def save(docs: list[Doc], path: str | Path) -> None:
    Path(path).write_text("".join(json.dumps(d.to_json(), ensure_ascii=False) + "\n" for d in docs), encoding="utf-8")


def load(path: str | Path) -> list[Doc]:
    return [Doc.from_json(json.loads(line)) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
