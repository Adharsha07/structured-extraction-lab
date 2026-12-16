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
