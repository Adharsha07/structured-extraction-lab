import json
from pathlib import Path

from extractlab import data
from extractlab.cli import main

ROOT = Path(__file__).resolve().parent.parent


def test_generation_is_deterministic():
    assert [d.to_json() for d in data.generate()] == [d.to_json() for d in data.generate()]


def test_committed_files_match_generator():
    assert [d.to_json() for d in data.load(ROOT / "data/invoices.jsonl")] == [d.to_json() for d in data.generate()]
    assert [d.to_json() for d in data.load(ROOT / "data/holdout.jsonl")] == [
        d.to_json() for d in data.generate_holdout()]


def test_every_template_appears():
    assert {d.template for d in data.generate()} == set(data.TEMPLATES)


def test_cli_eval_gate(capsys):
    assert main(["eval", "--min-accuracy", "0.95", "--min-valid", "1.0"]) == 0
    assert main(["eval", "--extractor", "tax_as_total", "--min-accuracy", "0.95"]) == 1


def test_cli_eval_json(capsys):
    main(["eval", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert out["field_accuracy"] == 1.0 and out["documents"] == 40


def test_cli_extract(tmp_path, capsys):
    f = tmp_path / "doc.txt"
    f.write_text(data.generate()[0].text, encoding="utf-8")
    assert main(["extract", str(f)]) == 0
    assert json.loads(capsys.readouterr().out)["invoice_number"].startswith("INV-")


def test_cli_gallery_and_schema(capsys):
    assert main(["gallery"]) == 0
    assert "tax_as_total" in capsys.readouterr().out
    assert main(["schema", "--json-schema"]) == 0
    assert json.loads(capsys.readouterr().out)["title"] == "invoice"


def test_cli_gen(tmp_path):
    assert main(["gen", "--out-dir", str(tmp_path)]) == 0
    assert (tmp_path / "invoices.jsonl").exists() and (tmp_path / "holdout.jsonl").exists()
