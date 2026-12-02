"""Copy the primary runs of one system from an earlier run into a new run directory, so a comparison run only has to
execute the new variant on the same cases (the shared agent results are reused, not re-run).
  python reuse_runs.py --from final --to f7-fast --system agent
"""
import argparse
import os

ap = argparse.ArgumentParser()
ap.add_argument("--from", dest="src", required=True)
ap.add_argument("--to", required=True)
ap.add_argument("--system", default="agent")
a = ap.parse_args()
import json
os.makedirs(f"results/{a.to}", exist_ok=True)
dst = f"results/{a.to}/records.jsonl"
have = {(r["system"], r["case_id"], r["kind"]) for r in map(json.loads, open(dst))} if os.path.exists(dst) else set()
n = 0
with open(dst, "a") as f:
    for line in open(f"results/{a.src}/records.jsonl"):
        r = json.loads(line)
        if r["system"] == a.system and r["kind"] == "primary" and (r["system"], r["case_id"], r["kind"]) not in have:
            f.write(line)
            n += 1
print(f"reused {n} {a.system} runs from {a.src}")
