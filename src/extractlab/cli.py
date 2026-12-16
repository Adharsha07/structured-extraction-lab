"""Command line: extractlab gen | eval | gallery | extract | schema"""

from __future__ import annotations

import argparse
import json
import sys

from . import data
from .broken import BROKEN
from .extractors import LLMExtractor, RuleExtractor, fake_llm
from .gallery import build, format_rows
from .pipeline import run
from .schema import INVOICE_SCHEMA
from .scoring import evaluate, format_report


def _extractor(name: str):
    options = {"rule": RuleExtractor(), "llm_fake": LLMExtractor(fake_llm, name="llm_fake")}
    options.update({b.name: b for b in BROKEN})
    if name not in options:
        raise SystemExit(f"unknown extractor {name!r}; choose from {', '.join(options)}")
    return options[name]


def _docs(args) -> list[data.Doc]:
    if args.data:
        return data.load(args.data)
    if getattr(args, "holdout", False):
        return data.generate_holdout()
    return data.generate(args.n, args.seed)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="extractlab", description="Messy text in, checked JSON out.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def data_args(sp):
        sp.add_argument("--data", help="JSONL file of labeled docs (default: generate in memory)")
        sp.add_argument("--n", type=int, default=40)
        sp.add_argument("--seed", type=int, default=17)

    g = sub.add_parser("gen", help="write the labeled test set and the held-out set to JSONL files")
    g.add_argument("--n", type=int, default=40)
    g.add_argument("--seed", type=int, default=17)
    g.add_argument("--out-dir", default="data")

    e = sub.add_parser("eval", help="score one extractor against the labeled test set")
    data_args(e)
    e.add_argument("--extractor", default="rule")
    e.add_argument("--holdout", action="store_true", help="score on the held-out chat-message layout")
    e.add_argument("--no-repair", action="store_true")
    e.add_argument("--retries", type=int, default=1)
    e.add_argument("--min-accuracy", type=float, default=None, help="exit 1 if field accuracy is below this")
    e.add_argument("--min-valid", type=float, default=None, help="exit 1 if the valid rate is below this")
    e.add_argument("--json", action="store_true")

    ga = sub.add_parser("gallery", help="run every extractor and show which check catches it")
    data_args(ga)

    x = sub.add_parser("extract", help="extract one document from a file or stdin")
    x.add_argument("file", help="path to a text file, or - for stdin")
    x.add_argument("--extractor", default="rule")

    s = sub.add_parser("schema", help="print the invoice schema")
    s.add_argument("--json-schema", action="store_true", help="print it as standard JSON Schema")

    args = p.parse_args(argv)

    if args.cmd == "gen":
        from pathlib import Path
        out = Path(args.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        for fname, docs in (("invoices.jsonl", data.generate(args.n, args.seed)),
                            ("holdout.jsonl", data.generate_holdout())):
            data.save(docs, out / fname)
            print(f"wrote {len(docs)} documents to {out / fname}")
        return 0

    if args.cmd == "eval":
        report = evaluate(_extractor(args.extractor), _docs(args), repair=not args.no_repair,
                          max_retries=args.retries)
        print(json.dumps(report.to_json(), indent=2) if args.json else format_report(report))
        failed = []
        if args.min_accuracy is not None and report.field_accuracy < args.min_accuracy:
            failed.append(f"field accuracy {report.field_accuracy:.1%} < {args.min_accuracy:.1%}")
        if args.min_valid is not None and report.valid_rate < args.min_valid:
            failed.append(f"valid rate {report.valid_rate:.1%} < {args.min_valid:.1%}")
        for f in failed:
            print(f"GATE FAILED: {f}", file=sys.stderr)
        return 1 if failed else 0

    if args.cmd == "gallery":
        print(format_rows(build(_docs(args))))
        return 0

    if args.cmd == "extract":
        text = sys.stdin.read() if args.file == "-" else open(args.file, encoding="utf-8").read()
        res = run(_extractor(args.extractor), text)
        print(json.dumps(res.record, indent=2, ensure_ascii=False))
        for a in res.attempts:
            for r in a.repairs:
                print(f"repair: {r}", file=sys.stderr)
        for i in res.issues:
            print(f"issue: {i}", file=sys.stderr)
        return 0 if res.valid else 2

    if args.cmd == "schema":
        print(json.dumps(INVOICE_SCHEMA.to_json_schema(), indent=2) if args.json_schema else INVOICE_SCHEMA.describe())
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
