from extractlab import data
from extractlab.extractors import LLMExtractor, RuleExtractor, fake_llm
from extractlab.grounding import grounding_issues
from extractlab.pipeline import run
from extractlab.schema import INVOICE_SCHEMA

DOCS = data.generate()


def test_rule_extractor_valid_on_every_doc():
    for doc in DOCS:
        assert run(RuleExtractor(), doc.text).issues == [], doc.id


def test_fake_llm_needs_repair_and_one_retry():
    res = run(LLMExtractor(fake_llm), DOCS[0].text)
    assert res.valid and res.repaired and res.retried and len(res.attempts) == 2
    first = {i.code for i in res.attempts[0].issues}
    assert first == {"missing_required"}  # fence was repaired; the forgotten currency needed a retry


def test_without_retry_the_llm_stays_invalid():
    res = run(LLMExtractor(fake_llm), DOCS[0].text, max_retries=0)
    assert not res.valid and {i.field for i in res.issues} == {"currency"}


def test_retry_prompt_lists_the_problems():
    seen = []
    ex = LLMExtractor(lambda p: seen.append(p) or fake_llm(p))
    run(ex, DOCS[0].text)
    assert "Problems with your previous answer" in seen[1] and "currency" in seen[1]


def test_grounding_accepts_reformatted_values():
    doc = next(d for d in DOCS if d.template == "receipt")  # prints 'INV 12345', upper-case vendor
    assert grounding_issues(doc.truth, doc.text, INVOICE_SCHEMA) == []


def test_grounding_flags_invented_values():
    doc = DOCS[0]
    fake = {**doc.truth, "customer_email": "ghost@nowhere.example", "total": 123456.78}
    flagged = {i.field for i in grounding_issues(fake, doc.text, INVOICE_SCHEMA)}
    assert flagged == {"customer_email", "total"}
