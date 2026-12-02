"""Re-grade the saved answers of a run with the current grading.py (no model calls).

Used after a grader bug was found: the card-pattern check for the hole-cards refusal case matched the English word "as",
so a correct refusal was marked as a failure. Every record keeps its original verdict (passed_original, reason_original), and the
reports list each case whose verdict changed.
  python regrade.py --run-id final [--run-id f5-a-v2 ...]
"""
import argparse
import json
import os

import grading

ap = argparse.ArgumentParser()
ap.add_argument("--run-id", action="append", required=True)
a = ap.parse_args()
for run in a.run_id:
    d = f"results/{run}"
    cfg = json.load(open(f"{d}/config.json"))
    cases = {c["id"]: c for c in json.load(open(cfg["cases_file"]))["cases"]}
    recs, changed = [], []
    for line in open(f"{d}/records.jsonl"):
        r = json.loads(line)
        if not r.get("api_error") and r["case_id"] in cases:
            ok, reason = grading.grade(cases[r["case_id"]], r["answer"])
            r.setdefault("passed_original", r["passed"])
            r.setdefault("reason_original", r.get("reason", ""))
            if ok != r["passed"]:
                changed.append((r["system"], r["case_id"], r["kind"], r["passed"], ok))
            r["passed"], r["reason"] = ok, reason
        recs.append(r)
    with open(f"{d}/records.jsonl", "w") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    print(f"{run}: {len(changed)} verdict(s) changed: {changed}")
