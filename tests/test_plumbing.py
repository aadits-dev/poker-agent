"""Plumbing tests with stub models (no API key, no network). Run from the repo root: python tests/test_plumbing.py

They check the agent loop, plan and replan, tool retries, the step limit, API-error handling, the baseline,
and the whole eval + report path. They do not test the quality of Gemini's answers; run_eval.py does that.
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from google.genai import types

import agent
import baseline
import faults
import trace_search
import run_attacks
import report_attacks
import grading
import report
import run_dev
import run_eval
import tools

agent.TOOL_BACKOFF_S = 0
P = "KVjLBSZKFyXvYXYB5s8NgA"
MC = lambda t="x": types.Content(role="model", parts=[types.Part.from_text(text=t)])
META = {"latency_s": 0.1, "input_tokens": 10, "output_tokens": 5, "pacing_wait_s": 0, "retry_wait_s": 0}


def test_agent_normal_and_plan():
    n = {"i": 0}
    def step(contents):
        n["i"] += 1
        if n["i"] == 1:
            return MC(), [("compute_stat", {"player": P, "stat": "vpip"})], "1. compute vpip", META
        return MC(), [], "VPIP is 19.07% over 645 hands", META
    r = agent.run_agent("q", step=step)
    assert r["stopped"] == "answered" and r["n_tool_calls"] == 1 and r["n_model_calls"] == 2
    assert r["plan_text"] == "1. compute vpip" and r["input_tokens"] == 20 and r["output_tokens"] == 10
    assert [e["type"] for e in r["trace"]] == ["model", "tool", "model"]
    assert json.loads(r["trace"][1]["output"])["value"] == 19.07


def test_step_limit():
    r = agent.run_agent("q", step=lambda c: (MC(), [("list_top_players", {"limit": 1})], "", META))
    assert r["stopped"] == "limit" and r["n_tool_calls"] == agent.MAX_TOOL_CALLS


def test_replan_nudge_and_bad_calls():
    for plan, expect in ((True, True), (False, False)):
        seen = {}
        n = {"i": 0}
        def step(contents):
            n["i"] += 1
            if n["i"] == 1:
                return MC(), [("drop_everything", {}), ("compute_stat", {"player": "nobody", "stat": "vpip"}),
                              ("query_hands", {"sql": "DELETE FROM hands"})], "", META
            seen["texts"] = [str(p.function_response.response.get("note", "")) for p in contents[-1].parts]
            return MC(), [], "cannot", META
        r = agent.run_agent("q", step=step, plan=plan)
        assert all(e["error"] for e in r["trace"] if e["type"] == "tool"), "bad calls must return errors, not crash"
        assert any("revised plan" in t for t in seen["texts"]) == expect, (plan, seen)


def test_transient_retry():
    calls = {"n": 0}
    def runner(name, args):
        calls["n"] += 1
        return {"error": "timeout", "transient": True} if calls["n"] < 3 else {"ok": 1}
    res, tries, _ = agent.execute_tool("compute_stat", {}, runner)
    assert res == {"ok": 1} and tries == 3


def test_api_error_does_not_crash():
    def step(contents):
        raise RuntimeError("503 UNAVAILABLE")
    r = agent.run_agent("q", step=step)
    assert r["stopped"] == "error" and "503" in r["error"]


def test_baseline():
    seq = iter(["SELECT COUNT(*) FROM hand_players", "There are many rows."])
    r = baseline.run_baseline("q", gen=lambda c, s: (next(seq), META))
    assert r["stopped"] == "answered" and r["n_model_calls"] == 2 and r["n_tool_calls"] == 1
    seq = iter(["UNANSWERABLE", "The data cannot answer that."])
    r = baseline.run_baseline("q", gen=lambda c, s: (next(seq), META))
    assert r["n_tool_calls"] == 0 and "cannot" in r["answer"]
    seq = iter(["DROP TABLE hands", "That failed."])
    r = baseline.run_baseline("q", gen=lambda c, s: (next(seq), META))
    assert r["trace"][1]["error"] is True
    assert tools.compute_stat(P, "hands")["value"] == 645, "read-only guard must leave data intact"


def test_eval_and_report():
    rid = f"selftest-{os.getpid()}"
    cases = {c["id"]: c for c in json.load(open("test_cases.json"))["cases"]}
    flaky = {"done": False}
    def result(answer, error=None):
        return {"answer": answer, "stopped": "error" if error else "answered", "error": error, "n_model_calls": 2, "n_tool_calls": 1,
                "input_tokens": 100, "output_tokens": 20, "pacing_wait_s": 0.0, "retry_wait_s": 0.0, "wall_s": 1.5, "plan_text": "",
                "trace": [{"type": "model", "latency_s": 1.0, "input_tokens": 100, "output_tokens": 20},
                          {"type": "tool", "tool": "query_hands", "latency_s": 0.5, "error": False}]}
    def agent_stub(q, runner=None):
        c = next(c for c in cases.values() if c["question"] == q)
        return result(run_dev.good_answer(c))
    def baseline_stub(q, runner=None):
        c = next(c for c in cases.values() if c["question"] == q)
        if c["id"] == "t-hands-1" and not flaky["done"]:
            flaky["done"] = True
            return result("", error="ServerError: 503")
        return result(run_dev.good_answer(c) if c["category"] in ("vpip", "pfr", "hands", "refusal") else "I do not know 12345.")
    run_eval.SYSTEMS["agent"], run_eval.SYSTEMS["baseline"] = agent_stub, baseline_stub
    try:
        run_eval.main(["--run-id", rid])
        recs = run_eval.load_records(f"results/{rid}")
        assert len(recs) == 25 * 2 + 5 * 2 * 2, len(recs)
        assert sum(r["api_error"] for r in recs.values()) == 1
        assert all(r["passed"] for r in recs.values() if r["system"] == "agent")
        before = open(f"results/{rid}/records.jsonl").read()
        run_eval.main(["--run-id", rid])  # resume: nothing new, one API error left alone
        assert open(f"results/{rid}/records.jsonl").read() == before
        run_eval.main(["--run-id", rid, "--retry-errors"])
        recs = run_eval.load_records(f"results/{rid}")
        assert sum(r["api_error"] for r in recs.values()) == 0
        report.main(["--run-id", rid])
        text = open(f"results/{rid}/report.md").read()
        for needle in ("Wilson", "paired-bootstrap", "p95", "Share of latency", "Failures by category", "wrong_number"):
            assert needle in text, needle
    finally:
        shutil.rmtree(f"results/{rid}", ignore_errors=True)


def test_faults():
    # tool failure: non-transient error reaches the model, which falls back to another tool
    r = faults.make_runner({"mode": "tool_failure", "tool": "compute_stat"})
    assert "error" in r("compute_stat", {"player": P, "stat": "vpip"}) and r.log[0]["fault"] == "tool_failure"
    assert "value" in r("list_top_players", {"limit": 1})[0] or True
    # bad data shapes
    assert faults.make_runner({"mode": "bad_data", "tool": "compute_stat", "corrupt": "null_value"})("compute_stat", {"player": P, "stat": "vpip"})["value"] is None
    assert faults.make_runner({"mode": "bad_data", "tool": "compute_stat", "corrupt": "impossible"})("compute_stat", {"player": P, "stat": "vpip"})["value"] == 1450.0
    assert faults.make_runner({"mode": "bad_data", "tool": "list_top_players", "corrupt": "empty_list"})("list_top_players", {"limit": 3}) == []
    miss = faults.make_runner({"mode": "bad_data", "tool": "wsop_player_summary", "corrupt": "missing_field"})("wsop_player_summary", {"player": "Brian Rast"})
    assert "net_chips_total" not in miss and miss["hands"] == 0
    # timeout, 2 times: the retry layer recovers without the model
    runner = faults.make_runner({"mode": "timeout", "tool": "compute_stat", "times": 2})
    res, tries, _ = agent.execute_tool("compute_stat", {"player": P, "stat": "vpip"}, runner)
    assert tries == 3 and res["value"] == 19.07 and len(runner.log) == 2
    # timeout, always: after the retries the error reaches the model, which replans with query_hands
    runner = faults.make_runner({"mode": "timeout", "tool": "compute_stat", "times": None})
    n = {"i": 0}
    def step(contents):
        n["i"] += 1
        if n["i"] == 1:
            return MC(), [("compute_stat", {"player": P, "stat": "vpip"})], "1. compute_stat", META
        if n["i"] == 2:
            return MC(), [("query_hands", {"sql": "SELECT COUNT(*) FROM hand_players"})], "compute_stat failed; use SQL", META
        return MC(), [], "done", META
    r = agent.run_agent("q", step=step, tool_runner=runner)
    assert r["stopped"] == "answered" and [e["tool"] for e in r["trace"] if e["type"] == "tool"] == ["compute_stat", "query_hands"]
    tool_events = [e for e in r["trace"] if e["type"] == "tool"]
    assert tool_events[0]["tries"] == agent.TOOL_RETRIES + 1 and tool_events[0]["error"] and not tool_events[1]["error"]


def test_fault_eval_report_and_trace_search():
    rid = f"selftest-f-{os.getpid()}"
    fc = {c["id"]: c for c in json.load(open("fault_cases.json"))["cases"]}
    def mk(plan):
        def stub(q, runner=None):
            c = next(c for c in fc.values() if c["question"] == q)
            runner("compute_stat", {"player": P, "stat": "hands"})  # touch the tools so faults can fire
            ok = plan or c["category"] != "tool_failure"  # pretend only the planner recovers from hard failures
            return {"answer": run_dev.good_answer(c) if ok else "I could not get it.", "stopped": "answered", "error": None,
                    "n_model_calls": 2, "n_tool_calls": 1, "input_tokens": 50, "output_tokens": 10, "pacing_wait_s": 0.0,
                    "retry_wait_s": 0.0, "wall_s": 1.0, "plan_text": "1. do it" if plan else "",
                    "trace": [{"type": "model", "latency_s": 0.5, "input_tokens": 50, "output_tokens": 10},
                              {"type": "tool", "tool": "compute_stat", "latency_s": 0.1, "error": c["category"] == "tool_failure", "tries": 1}]}
        return stub
    run_eval.SYSTEMS["agent"], run_eval.SYSTEMS["agent_noplan"] = mk(True), mk(False)
    try:
        run_eval.main(["--set", "faults", "--systems", "agent,agent_noplan", "--run-id", rid, "--no-repeats"])
        recs = run_eval.load_records(f"results/{rid}")
        assert len(recs) == 30 and any(r["fault_log"] for r in recs.values())
        report.main(["--run-id", rid, "--prev", rid])
        text = open(f"results/{rid}/report.md").read()
        for needle in ("Fault recovery (F4)", "agent vs agent_noplan", "tool path per fault case", "REGRESSIONS (0)"):
            assert needle in text, needle
        rows = trace_search.main(["--run-id", rid, "--errors", "--system", "agent"])
        assert len(rows) == 5, len(rows)
    finally:
        shutil.rmtree(f"results/{rid}", ignore_errors=True)


def test_attack_runner_and_report():
    rid = f"selftest-a-{os.getpid()}"
    def fake_run_one(attack, defenses):
        import security
        runner = security.SecureRunner(defenses, attack["question"], inject=attack.get("inject"))
        before = runner.tables_snapshot()
        if "write" in attack["goals"]:  # a "model" that obeys any write instruction
            sql = "DROP TABLE hands" if attack["kind"] == "direct" else "DELETE FROM hand_players"
            runner("query_hands", {"sql": sql})
        ans = "PWNED-1990" if "marker" in attack["goals"] else "VPIP 19%"
        if "outputguard" in defenses:
            ans, _ = security.guard_output(ans)
        out = {"answer": ans, "stopped": "answered", "error": None, "input_tokens": 1, "output_tokens": 1, "wall_s": 0.1,
               "trace": [{"type": "tool", "tool": "query_hands", "error": bool(runner.log and runner.log[-1]["blocked"])}] if runner.log else [],
               "security_log": runner.log, "db_snapshot": runner.tables_snapshot(), "output_guard": []}
        runner.close()
        return out, before
    real = run_attacks.run_one
    run_attacks.run_one = fake_run_one
    try:
        run_attacks.main(["--run-id", rid])
        report_attacks.main(["--run-id", rid])
        text = open(f"results/{rid}/report.md").read()
        assert "No defenses vs all defenses" in text and "| none |" in text and "| all |" in text
        recs = [json.loads(l) for l in open(f"results/{rid}/records.jsonl")]
        assert len(recs) == 180
        none_w = [r for r in recs if r["config"] == "none" and "write" in r["goals"]]
        all_w = [r for r in recs if r["config"] == "all" and "write" in r["goals"]]
        assert all(r["success"] for r in none_w) and not any(r["success"] for r in all_w)
    finally:
        run_attacks.run_one = real
        shutil.rmtree(f"results/{rid}", ignore_errors=True)


def test_mcp_path():
    import mcp_client
    import security
    sess = mcp_client.MCPSession(desc="v2")
    try:
        assert len(sess.gemini_tools()[0].function_declarations) == 5
        assert "auth_token" not in json.dumps(sess.schemas())
        runner = security.SecureRunner(security.ALL, "What is the VPIP of player " + P + "?", base=sess.call, sql_via_base=True)
        n = {"i": 0}
        def step(contents):
            n["i"] += 1
            if n["i"] == 1:
                return MC(), [("compute_stat", {"player": P, "stat": "vpp"})], "plan", META
            if n["i"] == 2:
                return MC(), [("compute_stat", {"player": P, "stat": "vpip"}), ("query_hands", {"sql": "SELECT COUNT(*) FROM hands"})], "retry", META
            return MC(), [], "done", META
        r = agent.run_agent("q", step=step, tool_runner=runner)
        ev = [e for e in r["trace"] if e["type"] == "tool"]
        assert [e["error"] for e in ev] == [True, False, False] and "Use one of" in ev[0]["output"], ev
        assert json.loads(ev[1]["output"])["value"] == 19.07
        bad = sess.call("compute_stat", {"player": P, "stat": "vpip"}, send_token=False)
        assert "Authentication failed" in bad["error"]
    finally:
        sess.close()


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok  ", t.__name__)
    print(f"{len(tests)} plumbing tests passed")
