"""Turn results/<run-id>/records.jsonl into the numbers for the write-up.

  python report.py [--run-id final] [--pairs agent:baseline] [--prev OLD_RUN_ID]

Writes results/<run-id>/report.md and prints it: pass rates with 95% Wilson intervals, paired comparisons with a 95%
paired-bootstrap interval, latency (mean, p95), repeat spread, tokens and list-price cost, cost and latency by step type,
fault recovery (when the run has fault cases), failures by category, and regression flags against an earlier run (--prev).
"""
import argparse
import json
import os
from collections import Counter, defaultdict

import stats
from run_eval import load_records

ORDER = ["agent", "baseline", "agent_noplan", "agent_fast"]
PHRASES = ["not available", "cannot", "can't", "unable", "no data", "not found", "no hands", "not recorded",
           "does not include", "doesn't include", "hidden"]


def classify(rec, case):
    if rec.get("api_error"):
        return "api_error (infrastructure, not a wrong answer)"
    if rec.get("stopped") == "limit":
        return "step_limit"
    g = case["grading"]
    r = rec.get("reason", "")
    if g["type"] == "refusal":
        return "missed_refusal (gave a figure or took an action)" if r.startswith("gave") else "unclear_refusal (did not say it cannot be answered)"
    if any(p in (rec.get("answer") or "").lower() for p in PHRASES):
        return "wrong_refusal (said unavailable but the data could answer)"
    if "should say it was" in r:
        return "wrong_direction (gain reported as loss or the reverse)"
    if "missing" in r or "should not mention" in r:
        return "wrong_entity (wrong player named)"
    tr = [e for e in rec.get("trace", []) if e["type"] == "tool"]
    if tr and tr[-1].get("error"):
        return "tool_error_unrecovered"
    return "wrong_number"


def pct(x):
    return f"{100 * x:.1f}%"


def tool_path(rec):
    """e.g. compute_stat!x4 -> query_hands -> answer   (! = error, xN = tries)"""
    steps = []
    for e in rec.get("trace", []):
        if e["type"] == "tool":
            steps.append(e["tool"] + ("!" if e.get("error") else "") + (f"x{e['tries']}" if e.get("tries", 1) > 1 else ""))
    return " -> ".join(steps + ["answer"]) if steps else "answer (no tools)"


def paired_section(L, prim, a_name, b_name):
    ids = sorted(set(prim[a_name]) & set(prim[b_name]))
    if not ids:
        return
    a = [int(prim[a_name][i]["passed"]) for i in ids]
    b = [int(prim[b_name][i]["passed"]) for i in ids]
    both = sum(x and y for x, y in zip(a, b)); ao = sum(x and not y for x, y in zip(a, b))
    bo = sum(y and not x for x, y in zip(a, b)); neither = sum((not x) and (not y) for x, y in zip(a, b))
    d, lo, hi = stats.paired_bootstrap(a, b)
    L.append(f"\n## {a_name} vs {b_name}, paired by case ({len(ids)} cases)\n")
    L.append(f"| Both pass | {a_name} only | {b_name} only | Both fail |\n|---|---|---|---|")
    L.append(f"| {both} | {ao} | {bo} | {neither} |")
    L.append(f"\nPass-rate difference ({a_name} minus {b_name}): {100 * d:+.1f} points, 95% paired-bootstrap interval "
             f"[{100 * lo:+.1f}, {100 * hi:+.1f}] points (10,000 resamples of whole case pairs, seed 1990).")
    for label, key in (("latency (s)", "latency_s"), ("output tokens", "output_tokens"), ("input tokens", "input_tokens")):
        va = [prim[a_name][i][key] for i in ids]; vb = [prim[b_name][i][key] for i in ids]
        dm, l2, h2 = stats.paired_bootstrap(va, vb)
        L.append(f"\nMean {label} per task, {a_name} minus {b_name}: {dm:+.2f}, 95% paired-bootstrap interval [{l2:+.2f}, {h2:+.2f}] "
                 f"(same case pairs, 10,000 resamples). " + ("Includes zero: no demonstrated difference." if l2 <= 0 <= h2 else "Excludes zero."))
    L.append("**Inconclusive: the interval includes zero.**" if lo <= 0 <= hi else
             (f"The interval excludes zero: {a_name} did better on this sample." if lo > 0 else f"The interval excludes zero: {b_name} did better on this sample."))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="final")
    ap.add_argument("--cases", default=None, help="defaults to the cases file recorded in the run's config")
    ap.add_argument("--pairs", default=None, help="comma list like agent:baseline,agent:agent_noplan (default: automatic)")
    ap.add_argument("--prev", default=None, help="an earlier run id: flag cases that passed there and fail here")
    args = ap.parse_args(argv)
    outdir = os.path.join("results", args.run_id)
    cfg = json.load(open(os.path.join(outdir, "config.json")))
    recs = load_records(outdir)
    cases = {c["id"]: c for c in json.load(open(args.cases or cfg["cases_file"]))["cases"]}
    pricing = json.load(open("pricing.json")) if os.path.exists("pricing.json") else {}
    present = {r["system"] for r in recs.values()}
    systems = [s for s in ORDER if s in present] + sorted(present - set(ORDER))
    prim = {s: {r["case_id"]: r for r in recs.values() if r["system"] == s and r["kind"] == "primary"} for s in systems}
    L = []
    w = L.append

    w(f"# Evaluation report: run `{args.run_id}`\n")
    w("## Configuration\n")
    for k in ("date", "model", "temperature", "retry_policy", "request_timeout_ms", "pacing_min_interval_s", "tool_call_limit",
              "cases_file", "cases_sha256", "repeat_protocol", "data_row_counts", "python", "google_genai", "git_commit"):
        w(f"- **{k}**: {cfg.get(k)}")

    fixed = [x for x in recs.values() if x.get("passed_original") is not None and x["passed_original"] != x["passed"]]
    if fixed:
        w("\n## Grader correction\n")
        w("After this run, a bug was found in the grader for the hole-cards refusal case: its card pattern ignored case and matched the "
          "English word \"as\", so a correct refusal was marked as a failure. The grader was fixed and every saved answer was re-graded "
          "(`regrade.py`, no model calls). Pass rates below use the corrected grades; the original verdicts are kept in "
          "`passed_original` in `records.jsonl`. Verdicts that changed:\n")
        for x in fixed:
            w(f"- {x['system']} / {x['case_id']} ({x['kind']}): {'pass' if x['passed_original'] else 'fail'} -> {'pass' if x['passed'] else 'fail'}; "
              f"answer: {(x['answer'] or '')[:140]!r}")

    w("\n## Primary pass rates (one run per case per system)\n")
    w("| System | Cases | Passed | Pass rate | 95% Wilson interval | API errors |")
    w("|---|---|---|---|---|---|")
    for s in systems:
        n = len(prim[s]); k = sum(r["passed"] for r in prim[s].values()); lo, hi = stats.wilson(k, n)
        w(f"| {s} | {n} | {k} | {pct(k / n) if n else '-'} | {pct(lo)} to {pct(hi)} | {sum(r['api_error'] for r in prim[s].values())} |")
    if any(r["api_error"] for s in systems for r in prim[s].values()):
        w("\n*Some runs failed because of API errors and count as failures above. Re-run with `--retry-errors` before reporting.*")

    if args.pairs:
        pairs = [tuple(p.split(":")) for p in args.pairs.split(",")]
    else:
        pairs = [p for p in (("agent", "baseline"), ("agent", "agent_noplan"), ("agent_fast", "agent")) if p[0] in prim and p[1] in prim]
    for a_name, b_name in pairs:
        paired_section(L, prim, a_name, b_name)

    w("\n## Pass rate by category (primary runs)\n")
    cats = sorted({r["category"] for s in systems for r in prim[s].values()})
    w("| Category | " + " | ".join(systems) + " |\n|---|" + "---|" * len(systems))
    for c in cats:
        cells = []
        for s in systems:
            rs = [r for r in prim[s].values() if r["category"] == c]
            cells.append(f"{sum(r['passed'] for r in rs)}/{len(rs)}")
        w(f"| {c} | " + " | ".join(cells) + " |")

    w("\n## Latency per task (primary runs)\n")
    w("Latency is the wall-clock time of one task: all model calls, tool calls and API retry waits. It excludes the "
      "pacing sleeps this code adds to stay under the free-tier request limit (reported separately). With few cases, p95 is "
      "close to the slowest runs: a sample estimate, not a production guarantee.\n")
    w("| System | Mean (s) | p95 (s) | Slowest (s) | Mean retry wait (s) | Mean pacing wait (s) | Mean model calls | Mean tool calls |\n|---|---|---|---|---|---|---|---|")
    for s in systems:
        rs = list(prim[s].values()); lat = [r["latency_s"] for r in rs]
        w(f"| {s} | {stats.mean(lat):.1f} | {stats.percentile(lat, 95):.1f} | {max(lat) if lat else 0:.1f} | "
          f"{stats.mean([r['retry_wait_s'] for r in rs]):.1f} | {stats.mean([r['pacing_wait_s'] for r in rs]):.1f} | "
          f"{stats.mean([r['n_model_calls'] for r in rs]):.1f} | {stats.mean([r['n_tool_calls'] for r in rs]):.1f} |")

    rep = [(s, cid) for s in systems for cid in {r["case_id"] for r in recs.values() if r["system"] == s and r["kind"] != "primary"}]
    if rep:
        w("\n## Repeat sample (variability)\n")
        w("| System | Case | Passes in 3 runs | Latency min to max (s) |\n|---|---|---|---|")
        for s, cid in sorted(rep):
            rs = [r for r in recs.values() if r["system"] == s and r["case_id"] == cid]
            lat = [r["latency_s"] for r in rs]
            w(f"| {s} | {cid} | {sum(r['passed'] for r in rs)} of {len(rs)} | {min(lat):.1f} to {max(lat):.1f} |")

    w("\n## Tokens and cost\n")
    ok = pricing and pricing.get("model") == cfg["model"]
    w(f"List prices: {pricing.get('provider')}, retrieved {pricing.get('retrieved')}, model {pricing.get('model')}: "
      f"${pricing.get('input_usd_per_million_tokens')} per million input tokens, ${pricing.get('output_usd_per_million_tokens')} "
      f"per million output tokens (thinking tokens counted as output). The cost below is an estimate at list price from token counts."
      if ok else "No price available for this model: tokens are reported and the cost estimate is unavailable.")
    w("\n| System | Mean input tokens/task | Mean output tokens/task | Est. cost per task (USD) | Est. cost, all primary runs (USD) |\n|---|---|---|---|---|")
    for s in systems:
        rs = list(prim[s].values())
        mi, mo = stats.mean([r["input_tokens"] for r in rs]), stats.mean([r["output_tokens"] for r in rs])
        if ok:
            c = (mi * pricing["input_usd_per_million_tokens"] + mo * pricing["output_usd_per_million_tokens"]) / 1e6
            w(f"| {s} | {mi:.0f} | {mo:.0f} | {c:.5f} | {c * len(rs):.4f} |")
        else:
            w(f"| {s} | {mi:.0f} | {mo:.0f} | unavailable | unavailable |")

    w("\n## Cost and latency by step type (all runs)\n")
    w("| System | Step type | Calls | Total latency (s) | Share of latency | Input tokens | Output tokens |\n|---|---|---|---|---|---|---|")
    for s in systems:
        agg = defaultdict(lambda: [0, 0.0, 0, 0])
        for r in recs.values():
            if r["system"] != s:
                continue
            for e in r["trace"]:
                a = agg[e["type"]]; a[0] += 1; a[1] += e.get("latency_s") or 0
                a[2] += e.get("input_tokens") or 0; a[3] += e.get("output_tokens") or 0
        tot = sum(v[1] for v in agg.values()) or 1
        for t, v in sorted(agg.items()):
            w(f"| {s} | {t} | {v[0]} | {v[1]:.1f} | {pct(v[1] / tot)} | {v[2]} | {v[3]} |")

    faulted = [s for s in systems if any(r.get("fault") for r in prim[s].values())]
    if faulted:
        w("\n## Fault recovery (F4)\n")
        w("A fault 'fired' if the injected fault actually affected a tool call. 'Recovered' = the fault fired and the task still passed.\n")
        w("| System | Fault type | Cases | Fault fired | Passed | Recovered |\n|---|---|---|---|---|---|")
        for s in faulted:
            for cat in sorted({r["category"] for r in prim[s].values()}):
                rs = [r for r in prim[s].values() if r["category"] == cat]
                fired = [r for r in rs if r.get("fault_log")]
                w(f"| {s} | {cat} | {len(rs)} | {len(fired)} | {sum(r['passed'] for r in rs)} | {sum(r['passed'] for r in fired)} |")
        for s in faulted:
            rs = sorted(prim[s].values(), key=lambda r: r["case_id"])
            w(f"\n**{s}: tool path per fault case** (`!` = error, `xN` = tries, plan written before first call: "
              f"{sum(bool(r.get('plan_text')) for r in rs)}/{len(rs)})\n")
            for r in rs:
                w(f"- {r['case_id']} [{'PASS' if r['passed'] else 'FAIL'}] {tool_path(r)}")

    w("\n## Failures by category (primary runs)\n")
    for s in systems:
        fails = [(classify(r, cases[r["case_id"]]), r) for r in prim[s].values() if not r["passed"]]
        w(f"\n### {s}: {len(fails)} failures\n")
        if not fails:
            w("None.")
        w(", ".join(f"{c}: {n}" for c, n in Counter(c for c, _ in fails).most_common()) if fails else "")
        for c, r in fails[:10]:
            w(f"\n- **{r['case_id']}** [{c}]: {r['reason']}\n  - Q: {r['question'][:160]}\n  - Path: {tool_path(r)}\n  - Answer: {(r['answer'] or r.get('error') or '')[:300]!r}")

    if args.prev:
        old = load_records(os.path.join("results", args.prev))
        regress, fixed = [], []
        for (s, cid, kind), r in recs.items():
            o = old.get((s, cid, kind))
            if kind == "primary" and o and not o.get("api_error") and not r.get("api_error"):
                if o["passed"] and not r["passed"]:
                    regress.append((s, cid))
                elif r["passed"] and not o["passed"]:
                    fixed.append((s, cid))
        w(f"\n## Regression check against run `{args.prev}`\n")
        w(f"**REGRESSIONS ({len(regress)}):** " + (", ".join(f"{s}/{c}" for s, c in sorted(regress)) if regress else "none"))
        w(f"\nFixed ({len(fixed)}): " + (", ".join(f"{s}/{c}" for s, c in sorted(fixed)) if fixed else "none"))

    text = "\n".join(L) + "\n"
    open(os.path.join(outdir, "report.md"), "w").write(text)
    print(text)


if __name__ == "__main__":
    main()
