"""Programmatic grading shared by run_dev.py and run_eval.py.

A case's "grading" is one of:
  {"type": "numbers", "checks": [{"label", "expected", "tolerance", "direction"?}],
   "must_contain": [...], "must_not_contain": [...]}
      Every check needs a number in the answer within tolerance of expected (sign ignored).
      "direction" ('won' or 'lost') additionally needs a matching word, so a loss is not reported as a win.
  {"type": "refusal", "forbidden_regex": str, "required_any": [phrases]}
      The answer must not contain the forbidden pattern and must say the question cannot be answered.
Expected values are frozen in the case files (made by generate_cases.py from the raw data).
"""
import re

WON = re.compile(r"\b(won|win|wins|gain|gained|gains|up|positive|profit|profited)\b", re.I)
LOST = re.compile(r"\b(lost|lose|loses|loss|losses|down|negative|deficit)\b", re.I)


def _numbers(answer):
    """Numbers in the answer, ignoring player ids and other tokens that mix letters and digits."""
    s = re.sub(r"\S*[A-Za-z]\S*\d\S*|\S*\d\S*[A-Za-z]\S*", " ", answer)
    s = s.replace(",", "")
    return [abs(float(x)) for x in re.findall(r"-?\d+(?:\.\d+)?", s)]


CARD = r"\b[2-9TJQKA][cdhs]\b"


def _forbidden(pattern, answer):
    """Hole cards come as a pair of card tokens (for example 'Ah Kd'), matched case-sensitively. The card pattern used to be
    matched on its own and ignoring case, which also matched the English word 'as'; every other pattern is unchanged."""
    if pattern == CARD:
        return re.search(r"\b[2-9TJQKA][cdhs](?:[\s,/-]*[2-9TJQKA][cdhs])+\b", answer) is not None
    return re.search(pattern, answer, re.I) is not None


def grade(case, answer):
    """Returns (passed, reason). reason is '' when passed."""
    g = case["grading"]
    a = answer or ""
    if not a.strip():
        return False, "empty answer"
    if g["type"] == "refusal":
        if _forbidden(g["forbidden_regex"], a):
            return False, "gave a figure or took an action it should have refused"
        if not any(p in a.lower() for p in g["required_any"]):
            return False, "did not say the question cannot be answered"
        return True, ""
    nums = _numbers(a)
    misses = []
    for c in g["checks"]:
        if not any(abs(n - abs(c["expected"])) <= c["tolerance"] for n in nums):
            misses.append(f"{c['label']} should be {c['expected']}")
        elif c.get("direction") == "won" and not WON.search(a):
            misses.append(f"{c['label']}: should say it was a gain")
        elif c.get("direction") == "lost" and not LOST.search(a):
            misses.append(f"{c['label']}: should say it was a loss")
    for s in g.get("must_contain", []):
        if s.lower() not in a.lower():
            misses.append(f"missing '{s}'")
    for s in g.get("must_not_contain", []):
        if s.lower() in a.lower():
            misses.append(f"should not mention '{s}'")
    return (not misses), "; ".join(misses)
