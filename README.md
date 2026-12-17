# structured-extraction-lab

**Messy text in, checked JSON out.** A small, offline Python project that pulls fields out of
invoices (formal PDFs, billing emails, noisy till receipts, supplier-portal exports) into a JSON
record, then proves the record is right: schema validation, repair, retry with feedback, a
"is this value really in the document?" check, and per-field accuracy against labeled answers.

No API key, no dependencies beyond the Python standard library. An LLM can be plugged in with one function.

## The idea in plain words

Businesses get the same information in a hundred layouts. Turning that into rows a database can
use is called *structured extraction*, and it's one of the most common jobs given to LLMs today.
The hard part isn't getting *an* answer, it's knowing when the answer is wrong. This project
puts four guards around any extractor:

| Guard | Question it answers | Catches |
|---|---|---|
| **Repair** | Can the output be reformatted into the right shape without changing what it says? | code fences, chatty prose, trailing commas, `"$1,188.00"` instead of `1188.0` |
| **Schema validation** | Does the record keep the contract (types, required fields, formats, ranges, cross-field rules)? | missing fields, bad dates, due date before issue date |
| **Grounding** | Does each value actually appear in the source document? | invented emails and dates (hallucinations) |
| **Scoring vs. labels** | Is it the *right* value? | valid, grounded, but wrong answers |

When validation fails, the pipeline can **retry**: it sends the extractor the list of problems,
the way you'd hand an LLM its mistakes and ask again.

## Architecture and flow

### Architecture diagram

This shows the parts of the package and how a document moves from its source, through an extractor and the checks, to a score or a CLI result.

```mermaid
flowchart TB
    subgraph INPUTS["Inputs"]
        GEN["data.py generate<br/>40 labeled docs, 4 layouts, seed 17"]
        HOLD["data.py generate_holdout<br/>12 chat-message docs, seed 99"]
        JSONL[("data/invoices.jsonl and holdout.jsonl<br/>written by extractlab gen")]
        FILE["One text file or stdin<br/>for example examples/billing_email.txt"]
    end

    subgraph IFACE["Interfaces"]
        direction LR
        CLI["cli.py extractlab<br/>gen, eval, gallery, extract, schema"]
        CI["GitHub Actions, Python 3.10 to 3.12<br/>pytest, eval gate, gallery"]
    end

    subgraph EXTRACT["Extractors"]
        RULE["RuleExtractor<br/>regex and keywords, returns a dict"]
        LLM["LLMExtractor<br/>schema prompt, returns text, has retry"]
        FAKE["fake_llm<br/>offline stand-in used by default"]
        BRK["broken.py<br/>6 extractors that fail on purpose"]
    end

    subgraph CHECKS["Checks: pipeline.py run and check"]
        RUN["run<br/>first attempt plus up to max_retries"]
        REP["repair.py<br/>parse_json and coerce"]
        VAL["schema.py validate<br/>INVOICE_SCHEMA, 9 fields, 2 cross-field rules"]
        GRD["grounding.py<br/>is each value in the document?"]
        PARSE["parsing.py<br/>dates, amounts, currency"]
    end

    subgraph EVAL["Evaluation"]
        direction LR
        SCORE["scoring.py evaluate<br/>per-field accuracy vs labels"]
        GAL["gallery.py build<br/>strict run vs full run per extractor"]
    end

    REAL["Your model client<br/>a complete function, not included"]

    CI --> CLI
    CLI -- "gen" --> JSONL
    GEN --> JSONL
    HOLD --> JSONL
    CLI -- "eval" --> SCORE
    CLI -- "gallery" --> GAL
    GAL -- "evaluate twice per extractor" --> SCORE
    GEN -- "default docs" --> SCORE
    HOLD -- "--holdout" --> SCORE
    JSONL -. "--data" .-> SCORE
    FILE --> CLI
    CLI -- "extract" --> RUN
    SCORE -- "run per document" --> RUN
    RUN -- "extract" --> RULE
    RUN -- "extract and retry with issues" --> LLM
    RUN -- "extract" --> BRK
    BRK -. "subclasses" .-> RULE
    LLM --> FAKE
    LLM -. "plug in" .-> REAL
    RUN --> REP
    REP --> VAL
    VAL --> GRD
    REP -.-> PARSE
    GRD -.-> PARSE
```

Documents are generated in memory by `data.py` unless `--data` points at a JSONL file; `extractlab gen` writes the same sets to `data/`. `run` in `pipeline.py` asks an extractor for output and passes it through repair, schema validation and grounding, which share the date and money parsing in `parsing.py`. Only `LLMExtractor` has a `retry` method, so only it gets a second attempt with the list of problems; it uses `fake_llm` offline, and a real model is plugged in as a `complete` function. `evaluate` scores every result against the labels, and the gallery compares each extractor with repair and retry off against the full pipeline.

### Step-by-step flow

This is one document going through `run` during `extractlab eval`, ending in the report and the optional accuracy gate.

```mermaid
flowchart TD
    S(["Start: document text and one extractor"]) --> X["extractor.extract on the text"]
    X --> T{"Output is a string?"}
    T -- "yes" --> PJ["parse_json: json.loads, then fences, extra text,<br/>trailing commas and quotes repaired if repair is on"]
    PJ --> OK{"Parsed as JSON?"}
    OK -- "no" --> PE["parse_error issue, empty record"]
    OK -- "yes" --> CO
    T -- "no, a dict" --> CO["coerce when repair is on: lossless type fixes,<br/>unknown fields dropped"]
    CO --> VA["validate against INVOICE_SCHEMA: required, type,<br/>format, enum, range and cross-field rules"]
    VA --> GR["grounding_issues: each value must appear in the document"]
    GR --> ANY{"Any issues?"}
    PE --> ANY
    ANY -- "yes" --> RT{"Extractor has retry and a retry is left?<br/>default max_retries 1"}
    RT -- "yes" --> RX["extractor.retry with the issue list in the prompt"]
    RX --> T
    RT -- "no" --> RES["Result: last attempt's record, issues and all attempts"]
    ANY -- "no" --> RES
    RES --> SC["evaluate compares each field with the label<br/>and counts valid, repaired and retried"]
    SC --> G{"Gate flag set and accuracy or valid rate below it?"}
    G -- "yes" --> E1(["End: report plus GATE FAILED, exit 1"])
    G -- "no" --> E2(["End: report, exit 0"])
```

Output that is already a dict skips JSON parsing, and output that cannot be parsed skips the other checks and goes straight to the issue list. Any remaining issue triggers a retry only for an extractor with a `retry` method while retries are left; otherwise the last attempt is kept with its issues. CI runs `extractlab eval --min-accuracy 0.95 --min-valid 1.0`, so the final decision is what fails the build when the rule extractor gets worse.

## Quick start

```bash
pip install -e ".[dev]"
extractlab eval                      # score the rule-based extractor on 40 labeled documents
extractlab eval --holdout            # ...and on a layout it has never seen (it falls apart)
extractlab gallery                   # run the broken extractors and see what catches each one
extractlab extract examples/billing_email.txt --extractor llm_fake
extractlab schema --json-schema      # the contract, as standard JSON Schema
pytest
```

## Results

Rule-based extractor on the 40-document test set: **100% field accuracy, 100% valid**.
On 12 held-out chat-message documents it has never seen: **33% field accuracy**. Hand-written
rules don't generalize, which is exactly the gap an LLM extractor fills, and exactly why you
need the checks below no matter which extractor you use.

`extractlab gallery`:

```
extractor              valid raw  valid after  field acc  caught by
rule                        100%         100%     100.0%  -
llm_fake                      0%         100%     100.0%  parse_error  -> fixed by repair/retry
prose_wrapper                 0%         100%     100.0%  parse_error  -> fixed by repair/retry
stringly_typed                0%         100%     100.0%  wrong_type  -> fixed by repair/retry
drops_invoice_number          0%           0%      88.9%  accuracy, missing_required
swapped_dates                30%          30%      84.4%  accuracy, cross_field
hallucinator                 38%          38%      91.7%  accuracy, not_grounded
tax_as_total                100%         100%      91.4%  accuracy
```

*valid raw* = output straight into the validator. *valid after* = after repair, grounding and one retry.
The last row is the lesson: an extractor can be 100% valid and still wrong 1 time in 12 per field.
Only scoring against labeled answers sees that.

## Plugging in a real LLM

`LLMExtractor` takes any function from prompt text to reply text:

```python
from extractlab import LLMExtractor, run

def complete(prompt: str) -> str:
    return my_client.generate(prompt)   # wrap whichever model API you use

result = run(LLMExtractor(complete), document_text, max_retries=1)
print(result.record, result.issues)
```

The prompt includes the schema description, asks for JSON only, says "use null, never guess",
and on retry lists the validator's complaints. `fake_llm` is an offline stand-in so tests and CI
run without a key.

## Layout

```
src/extractlab/
  schema.py      the contract: fields, types, rules, validate(), JSON Schema export
  parsing.py     dates, money and currency in all their spellings
  data.py        fictional labeled documents in 4 layouts (+1 held-out layout)
  extractors.py  RuleExtractor, LLMExtractor, fake_llm
  repair.py      fix JSON and types without inventing anything
  grounding.py   is each value really in the document?
  pipeline.py    extract -> repair -> validate -> ground -> retry
  scoring.py     per-field accuracy, valid / repaired / retried rates
  broken.py      six extractors that each fail in a realistic way
  gallery.py     which check catches which failure
  cli.py         extractlab gen | eval | gallery | extract | schema
data/            the generated test sets, committed (a test checks they match the generator)
```

CI runs the tests on Python 3.10-3.12 and fails the build if the rule extractor drops below
95% field accuracy or 100% valid output.

All companies, people and emails in the data are fictional (emails use the reserved `.example` domain).

## License

MIT
