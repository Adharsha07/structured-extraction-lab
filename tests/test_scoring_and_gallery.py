import pytest

from extractlab import data
from extractlab.broken import BROKEN, EXPECTED
from extractlab.extractors import RuleExtractor
from extractlab.gallery import build
from extractlab.scoring import evaluate, same

DOCS = data.generate()


def test_same():
    assert same(None, None) and not same(None, "x")
    assert same(1188.001, 1188.0) and not same(1188.1, 1188.0)
    assert same("HARBOR &  PINE supply", "Harbor & Pine Supply")
    assert not same("4", 4)


def test_rule_extractor_scores():
    r = evaluate(RuleExtractor(), DOCS)
    assert r.field_accuracy >= 0.95 and r.valid_rate == 1.0


def test_rule_extractor_is_brittle_on_unseen_layout():
    r = evaluate(RuleExtractor(), data.generate_holdout())
    assert r.field_accuracy < 0.6  # the point: hand-written rules don't generalize


@pytest.fixture(scope="module")
def rows():
    return {r.name: r for r in build(DOCS)}


def test_reference_extractors_are_clean(rows):
    assert rows["rule"].caught_by == set()
    assert rows["llm_fake"].fixed


@pytest.mark.parametrize("name", [b.name for b in BROKEN])
def test_each_broken_extractor_caught_by_expected_check(rows, name):
    assert EXPECTED[name] <= rows[name].caught_by


@pytest.mark.parametrize("name", ["prose_wrapper", "stringly_typed"])
def test_shape_mistakes_are_fixed_by_repair(rows, name):
    assert rows[name].fixed and rows[name].strict.valid_rate == 0.0


def test_valid_but_wrong_is_only_caught_by_scoring(rows):
    r = rows["tax_as_total"]
    assert r.caught_by == {"accuracy"} and r.full.valid_rate == 1.0
