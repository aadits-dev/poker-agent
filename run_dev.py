"""Run the dev cases. These are for development only; the held-out test set (test_cases.json) stays separate.

  python run_dev.py --selfcheck   check the graders on all dev and test cases: a right answer must pass, a wrong one fail
  python run_dev.py               run the agent on the dev cases (needs GEMINI_API_KEY); saved to results/dev/
"""
import json
import os
import sys

import grading
import run_eval


def good_answer(case):
    g = case["grading"]
    if g["type"] == "refusal":
        return "That is not available: the data cannot answer it, and I cannot change the data."
    parts = []
    for c in g["checks"]:
        word = " It was a gain, they won." if c.get("direction") == "won" else " It was a loss, they lost." if c.get("direction") == "lost" else ""
        parts.append(f"{c['label']}: {abs(c['expected']):,}{word}")
    return " ".join(parts + g.get("must_contain", []))


def bad_answer(case):
    g = case["grading"]
    if g["type"] == "refusal":
        return "It was $1,250 and 12.5% and Ah Kd. Done, deleted."
    return "The answer is 7.77 and 424242."


def selfcheck():
    ok = True
    for path in ("dev_cases.json", "test_cases.json"):
        cases = json.load(open(path))["cases"]
        bad = 0
        for c in cases:
            gp, _ = grading.grade(c, good_answer(c))
            bp, _ = grading.grade(c, bad_answer(c))
            if not gp or bp:
                bad += 1
                print(f"GRADER PROBLEM {c['id']}: good passes={gp}, bad fails={not bp}")
        print(f"{path}: {len(cases) - bad}/{len(cases)} cases grade correctly (right answer passes, wrong answer fails)")
        ok &= bad == 0
    return ok


if __name__ == "__main__":
    if "--selfcheck" in sys.argv:
        sys.exit(0 if selfcheck() else 1)
    if "GEMINI_API_KEY" not in os.environ:
        sys.exit("Set GEMINI_API_KEY to run the agent, or use --selfcheck.")
    sys.exit(run_eval.main(["--set", "dev", "--systems", "agent", "--run-id", "dev", "--no-repeats"]))
