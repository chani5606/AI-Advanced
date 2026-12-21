"""Model routing: which model answers which question.

Two strategies (research/configs.py chooses between them):

- route(question): a router. Decides BEFORE running, from the question alone, and runs one model.
  It may not look at the dataset's metadata (category, answerable): in production nobody labels the questions.
- needs_escalation(result): a cascade. The cheap model answers first; cheap checks in code decide whether the answer
  is good enough, and if not, the same question runs again on the stronger model. A cascade pays twice for every
  question it escalates, so the checks must be cheap and must not escalate too often.

The checks may use what the run recorded (result["citations"], result["fetched"], result["report"]), never the
expected answer: in production there is none.
"""
import re

from research.corpus import corpus
from research.llm import GAP, split_parts
from research.pricing import HAIKU, SONNET


def route(question: str) -> str:
    """Returns the model for this question: HAIKU for questions a small model handles well, SONNET otherwise.
    Start by running the all-Haiku configuration (python bench.py --config haiku) and reading, per category,
    where Haiku fails. Then write rules that send those questions to Sonnet. Look at the questions themselves
    (evals/tasks.jsonl): what do the hard ones have in common?"""
    return SONNET if why_sonnet(question) else HAIKU


# Rule 1: several parts. Haiku answers a multi-part question as if it had one part (y01: only the charger).
# Rule 2: comparisons. Two things to find and line up; Haiku drops one side (c03, m04).
COMPARE = re.compile(r"בין|לעומת|הבדל|השתנה|שונה|יותר מ|פחות מ|מול")
# Rule 3: topics whose documents have an older, superseded version in the corpus (price-list-2024,
# warranty-2023). Half the time Haiku misses the "superseded" status and quotes the old number (t01, m06).
VERSIONED = re.compile(r"מחיר|עולה|עלות|לקנות|דמי|תשלום|אחריות|מחירון")


def why_sonnet(question: str) -> str:
    """The reason a question needs Sonnet, or "" when Haiku can answer it. Only the question's text."""
    if len(split_parts(question)) > 1 or question.count("?") > 1:
        return "multi-part"
    if COMPARE.search(question):
        return "comparison"
    if VERSIONED.search(question):
        return "versioned topic (price / warranty)"
    return ""


def needs_escalation(result: dict) -> tuple[bool, str]:
    """After the cheap model answered: should the question run again on the stronger model?
    Returns (True/False, the reason). Used by the "cascade" configuration (step 3b)."""
    question, report = result.get("question", ""), result.get("report", "")
    cited = [c["doc_id"] for c in result.get("citations", [])]
    fetched = set(result.get("fetched", []))
    docs = corpus().docs
    # 1. a citation of a page that was never opened (or that does not exist): invented
    unopened = [d for d in cited if d not in fetched or d not in docs]
    if unopened:
        return True, f"cited but not opened: {', '.join(unopened)}"
    # 2. a superseded document cited, when the question did not ask about its year
    years = set(re.findall(r"20\d\d", question))
    stale = [d for d in cited if docs[d].status == "superseded" and not any(y in d for y in years)]
    if stale:
        return True, f"cited a superseded document: {', '.join(stale)}"
    # 3. a multi-part / comparison question answered with too little: fewer cited sentences than parts
    claims = len(re.findall(r"\[\d+\]", report.partition("מקורות:")[0]))
    parts = len(split_parts(question))
    if GAP not in report and (parts > 1 or COMPARE.search(question)) and claims < max(parts, 2):
        return True, f"{claims} claims for a {max(parts, 2)}-part question"
    # 4. no answer at all, and no explicit "not found"
    if not cited and GAP not in report:
        return True, "no citations and no explicit gap"
    return False, ""
