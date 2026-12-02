"""One command runs the evaluation: every case on every system, saved per case.

  python run_eval.py                         final test set, agent vs baseline, 5 repeat cases x 2 extra runs
  python run_eval.py --set dev --run-id dev  dev cases only (use these while changing code or prompts)
  python run_eval.py --retry-errors          re-run only the cases that failed because of an API error

Protocol (see README): one primary run per case per system; 5 representative cases are run 2 more times per
system (3 total) to check variability, and those repeats are kept out of the primary pass-rate denominator.
Results go to results/<run-id>/records.jsonl (one JSON line per run, with answer, score, tokens, timing, trace)
and results/<run-id>/config.json. The run resumes where it stopped if you start it again with the same run id.
"""
import argparse
import hashlib
import json
import os
import platform
import sqlite3
import subprocess
import sys
import time
from importlib import metadata

import grading
import llm

DEFAULT_RUN_ID = "final"


def _agent(q, tool_runner=None):
    import agent
    return agent.run_agent(q, plan=True, tool_runner=tool_runner)


def _agent_noplan(q, tool_runner=None):  # F4 comparison: the same tool-calling agent without a plan or replanning
    import agent
    return agent.run_agent(q, plan=False, tool_runner=tool_runner)


def _agent_fast(q, tool_runner=None):  # F7 experiment: the agent with the speed prompt rule
    import agent
    return agent.run_agent(q, plan=True, fast=True, tool_runner=tool_runner)


def _agent_lowthink(q, tool_runner=None):  # F7 second experiment: the agent with the model's thinking level set to LOW
    import agent
    return agent.run_agent(q, plan=True, thinking="LOW", tool_runner=tool_runner)


def _baseline(q, tool_runner=None):
    import baseline
    return baseline.run_baseline(q)


def _agent_mcp(q, tool_runner=None):  # F5: the same agent, but every tool is called through the MCP server
    import agent
    import mcp_client
    import security
    sess = mcp_client.get_session()
    runner = security.SecureRunner(security.ALL, q, base=sess.call, sql_via_base=True)
    return agent.run_agent(q, plan=True, tool_runner=runner, tool_specs=sess.gemini_tools())


SYSTEMS = {"agent_lowthink": _agent_lowthink, "agent_mcp": _agent_mcp, "agent": _agent, "baseline": _baseline, "agent_noplan": _agent_noplan, "agent_fast": _agent_fast}


def load_cases(path):
    d = json.load(open(path))
    return d["cases"], d.get("repeat_ids", [])


def load_records(outdir):
    recs = {}
    p = os.path.join(outdir, "records.jsonl")
    if os.path.exists(p):
        for line in open(p):
            if line.strip():
                r = json.loads(line)
                recs[(r["system"], r["case_id"], r["kind"])] = r  # later lines replace earlier ones (retries)
    return recs


def config_snapshot(args, cases_path, systems):
    import agent
    import llm
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception:
        commit = None
    counts = {}
    try:
        con = sqlite3.connect("file:hands.db?mode=ro", uri=True)
        for t in ("hands", "actions", "wsop_hands", "wsop_results"):
            counts[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    except Exception:
        pass
    try:
        genai_v = metadata.version("google-genai")
    except Exception:
        genai_v = None
    return {"run_id": args.run_id, "date": time.strftime("%Y-%m-%d %H:%M:%S"), "systems": systems,
            "model": llm.MODEL, "temperature": llm.TEMPERATURE,
            "retry_policy": f"{llm.MAX_ATTEMPTS} attempts per model call, waits 3/6/12/24 s; 429, 5xx and network errors retried; "
                            f"{agent.TOOL_RETRIES} tool retries with backoff {agent.TOOL_BACKOFF_S}s doubling",
            "request_timeout_ms": llm.REQUEST_TIMEOUT_MS, "pacing_min_interval_s": llm.MIN_CALL_INTERVAL_S,
            "tool_call_limit": agent.MAX_TOOL_CALLS, "cases_file": cases_path,
            "cases_sha256": hashlib.sha256(open(cases_path, "rb").read()).hexdigest()[:16],
            "repeat_protocol": f"{args.repeats} extra runs for the repeat cases (3 total per system), kept out of pass-rate denominators",
            "mcp_descriptions": os.environ.get("MCP_DESC", "v2") if "agent_mcp" in systems else None, "data_row_counts": counts, "python": platform.python_version(), "google_genai": genai_v, "git_commit": commit}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="test", help="test, dev, faults, or a path to a cases json file")
    ap.add_argument("--systems", default="agent,baseline")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--repeats", type=int, default=2, help="extra runs of each repeat case per system (default 2 = 3 total)")
    ap.add_argument("--no-repeats", action="store_true")
    ap.add_argument("--retry-errors", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--model", default=None, help="Gemini model id for this run (default: GEMINI_MODEL or gemini-3.5-flash)")
    ap.add_argument("--mcp-desc", default=None, choices=["v1", "v2"], help="MCP tool-description version (agent_mcp only)")
    args = ap.parse_args(argv)
    if args.model:
        llm.MODEL = args.model
    if args.mcp_desc:
        os.environ["MCP_DESC"] = args.mcp_desc
    cases_path = {"test": "test_cases.json", "dev": "dev_cases.json", "faults": "fault_cases.json"}.get(args.set, args.set)
    args.run_id = args.run_id or {"test": DEFAULT_RUN_ID, "dev": "dev", "faults": "f4-faults"}.get(args.set, "custom")
    if args.run_id == "commit":  # results saved per commit, so runs of different versions can be compared
        args.run_id = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "nocommit"
    systems = args.systems.split(",")
    cases, repeat_ids = load_cases(cases_path)
    if args.limit:
        cases = cases[:args.limit]
    by_id = {c["id"]: c for c in cases}
    outdir = os.path.join("results", args.run_id)
    os.makedirs(outdir, exist_ok=True)
    cfg_path = os.path.join(outdir, "config.json")
    if not os.path.exists(cfg_path):
        json.dump(config_snapshot(args, cases_path, systems), open(cfg_path, "w"), indent=2)
    recs = load_records(outdir)

    tasks = [(s, c, "primary") for c in cases for s in systems]
    if not args.no_repeats:
        tasks += [(s, by_id[rid], f"repeat{k}") for k in range(1, args.repeats + 1) for rid in repeat_ids if rid in by_id for s in systems]

    done = 0
    for system, case, kind in tasks:
        key = (system, case["id"], kind)
        old = recs.get(key)
        if old and not (args.retry_errors and old.get("api_error")):
            continue
        runner = None
        if case.get("fault"):
            import faults
            runner = faults.make_runner(case["fault"])
        out = SYSTEMS[system](case["question"], runner)
        api_error = out.get("stopped") == "error"
        passed, why = (False, f"api_error: {out.get('error')}") if api_error else grading.grade(case, out["answer"])
        rec = {"run_id": args.run_id, "system": system, "case_id": case["id"], "category": case["category"], "kind": kind,
               "question": case["question"], "answer": out["answer"], "passed": bool(passed), "reason": why,
               "api_error": api_error, "stopped": out["stopped"], "error": out.get("error"),
               "n_model_calls": out["n_model_calls"], "n_tool_calls": out["n_tool_calls"],
               "input_tokens": out["input_tokens"], "output_tokens": out["output_tokens"],
               "latency_s": out["wall_s"], "pacing_wait_s": round(out["pacing_wait_s"], 3),
               "retry_wait_s": round(out["retry_wait_s"], 3), "plan_text": out.get("plan_text", ""),
               "fault": case.get("fault"), "fault_log": runner.log if runner else None,
               "trace": out["trace"], "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")}
        with open(os.path.join(outdir, "records.jsonl"), "a") as f:
            f.write(json.dumps(rec) + "\n")
        recs[key] = rec
        done += 1
        print(f"{system:13} {case['id']:22} {kind:8} {'PASS' if passed else 'FAIL'}  {out['wall_s']:>6.1f}s  "
              f"calls={out['n_model_calls']}/{out['n_tool_calls']}  {why[:70]}", flush=True)
    errs = sum(1 for r in recs.values() if r.get("api_error"))
    print(f"\nran {done} new runs; {len(recs)} records in {outdir}; {errs} API errors"
          + ("  -> run again with --retry-errors" if errs else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
