"""extractlab: messy text in, schema-checked JSON out, with accuracy scores."""

from .extractors import LLMExtractor, RuleExtractor, fake_llm
from .pipeline import Result, run
from .schema import INVOICE_SCHEMA, Field, Issue, Rule, Schema, validate
from .scoring import evaluate

__all__ = ["INVOICE_SCHEMA", "Field", "Issue", "LLMExtractor", "Result", "Rule", "RuleExtractor", "Schema",
           "evaluate", "fake_llm", "run", "validate"]
__version__ = "0.1.0"
