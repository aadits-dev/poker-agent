"""F5 comparison: the agent calling tools through the MCP server, two models x two tool-description versions, same core test cases.
  python report_mcp.py --runs A_v1=f5-a-v1,B_v1=f5-b-v1,A_v2=f5-a-v2,B_v2=f5-b-v2
Writes results/f5-mcp/report.md."""
import argparse
import json
import os

import stats
from run_eval import load_records

DEFAULT = "A_v1=f5-a-v1,B_v1=f5-b-v1,A_v2=f5-a-v2,B_v2=f5-b-v2"


def load(run):
    cfg = json.load(open(f"results/{run}/config.json"))
    prim = {r["case_id"]: r for r in load_records(f"results/{run}").values() if r["system"] == "agent_mcp" and r["kind"] == "primary"}
    return cfg, prim


def tool_calls(rs):
    ev = [e for r in rs for e in r["trace"] if e["type"] == "tool"]
    return len(ev), sum(not e["error"] for e in ev)


def pair(L, name_a, a, name_b, b):
    ids = sorted(set(a) & set(b))
    x = [int(a[i]["passed"]) for i in ids]
    y = [int(b[i]["passed"]) for i in ids]
    both, xo = sum(p and q for p, q in zip(x, y)), sum(p and not q for p, q in zip(x, y))
    yo, nei = sum(q and not p for p, q in zip(x, y)), sum(not p and not q for p, q in zip(x, y))
    d, lo, hi = stats.paired_bootstrap(x, y)
    L.append(f"\n### {name_a} vs {name_b} ({len(ids)} cases)\n")
    L.append(f"| Both pass | {name_a} only | {name_b} only | Both fail |\n|---|---|---|---|\n| {both} | {xo} | {yo} | {nei} |")
    L.append(f"\nDifference ({name_a} minus {name_b}): {100*d:+.1f} points, 95% paired-bootstrap interval [{100*lo:+.1f}, {100*hi:+.1f}] "
             f"(10,000 resamples). " + ("**Inconclusive: the interval includes zero.**" if lo <= 0 <= hi else "The interval excludes zero."))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=DEFAULT)
    a = ap.parse_args(argv)
    runs = dict(p.split("=") for p in a.runs.split(","))
    data = {k: load(v) for k, v in runs.items()}
    L = ["# F5 evaluation: tool calls through the MCP server\n",
         "Same agent, same core test cases, tools served by `mcp_server.py` and called through `mcp_client.py`. "
         "Columns are model x tool-description version (v1 terse, v2 revised). "
         "Tool-call success = share of tool calls that returned no error.\n",
         "| Run | Model | Descriptions | Tasks | Passed | Pass rate | 95% Wilson | Tool calls | Tool calls without error | Tool-call success |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for k, (cfg, prim) in data.items():
        rs = list(prim.values())
        n, k_ = len(rs), sum(r["passed"] for r in rs)
        lo, hi = stats.wilson(k_, n) if n else (0, 0)
        tc, ok = tool_calls(rs)
        L.append(f"| {k} | {cfg['model']} | {cfg.get('mcp_descriptions')} | {n} | {k_} | {100*k_/max(n,1):.1f}% | {100*lo:.1f}% to {100*hi:.1f}% | "
                 f"{tc} | {ok} | {100*ok/max(tc,1):.1f}% |")
    L.append("\n## Description revision: before (v1) vs after (v2)")
    for m in ("A", "B"):
        if f"{m}_v1" in data and f"{m}_v2" in data:
            pair(L, f"{m}_v2", data[f"{m}_v2"][1], f"{m}_v1", data[f"{m}_v1"][1])
    L.append("\n## Two models (revised descriptions)")
    if "A_v2" in data and "B_v2" in data:
        pair(L, "A_v2", data["A_v2"][1], "B_v2", data["B_v2"][1])
    L.append("\n## Failures per run\n")
    for k, (cfg, prim) in data.items():
        for r in sorted(prim.values(), key=lambda r: r["case_id"]):
            if not r["passed"]:
                path = " -> ".join(e["tool"] + ("!" if e["error"] else "") for e in r["trace"] if e["type"] == "tool") or "no tools"
                L.append(f"- {k} {r['case_id']}: {r['reason']} (tools: {path})")
    text = "\n".join(L) + "\n"
    os.makedirs("results/f5-mcp", exist_ok=True)
    open("results/f5-mcp/report.md", "w").write(text)
    print(text)


if __name__ == "__main__":
    main()
