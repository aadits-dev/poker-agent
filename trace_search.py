"""Search the saved traces (F7). Every run in results/<run-id>/records.jsonl has its model and tool calls
with input, output, latency and token counts (API keys and emails redacted).

  python trace_search.py --run-id final --slowest 5                  slowest runs, with where the time went
  python trace_search.py --run-id final --tool query_hands --failed   failed runs that used query_hands
  python trace_search.py --run-id final --errors                      runs where any tool call returned an error
  python trace_search.py --run-id final --case t-compare-1 --show     print one run's full trace
"""
import argparse

from run_eval import load_records


def summary(r):
    model_s = sum(e.get("latency_s") or 0 for e in r["trace"] if e["type"] == "model")
    tool_s = sum(e.get("latency_s") or 0 for e in r["trace"] if e["type"] == "tool")
    tools = ",".join(e["tool"] + ("!" if e.get("error") else "") for e in r["trace"] if e["type"] == "tool") or "-"
    return (f"{r['system']:13} {r['case_id']:22} {r['kind']:8} {'PASS' if r['passed'] else 'FAIL'} total={r['latency_s']:>6.1f}s "
            f"model={model_s:>5.1f}s tools={tool_s:>4.1f}s tokens={r['input_tokens']}/{r['output_tokens']} calls={r['n_model_calls']}/{r['n_tool_calls']} [{tools}]")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="final")
    ap.add_argument("--system")
    ap.add_argument("--case")
    ap.add_argument("--tool", help="only runs that called this tool")
    ap.add_argument("--failed", action="store_true")
    ap.add_argument("--errors", action="store_true", help="only runs with a tool error")
    ap.add_argument("--min-latency", type=float, default=0)
    ap.add_argument("--slowest", type=int, default=0)
    ap.add_argument("--show", action="store_true", help="print the full trace of each match")
    a = ap.parse_args(argv)
    rows = list(load_records(f"results/{a.run_id}").values())
    if a.system:
        rows = [r for r in rows if r["system"] == a.system]
    if a.case:
        rows = [r for r in rows if r["case_id"] == a.case]
    if a.tool:
        rows = [r for r in rows if any(e.get("tool") == a.tool for e in r["trace"])]
    if a.failed:
        rows = [r for r in rows if not r["passed"]]
    if a.errors:
        rows = [r for r in rows if any(e.get("error") for e in r["trace"] if e["type"] == "tool")]
    rows = [r for r in rows if r["latency_s"] >= a.min_latency]
    rows.sort(key=lambda r: -r["latency_s"]) if a.slowest else rows.sort(key=lambda r: (r["system"], r["case_id"], r["kind"]))
    rows = rows[:a.slowest] if a.slowest else rows
    for r in rows:
        print(summary(r))
        if a.show:
            for e in r["trace"]:
                if e["type"] == "model":
                    print(f"    model #{e['n']} {e.get('latency_s')}s tokens={e.get('input_tokens')}/{e.get('output_tokens')} calls={e.get('tool_calls')}\n      in:  {e.get('input')}\n      out: {e.get('output')}")
                else:
                    print(f"    tool {e['tool']} {e.get('latency_s')}s tries={e.get('tries')} error={e.get('error')}\n      args: {e.get('args')}\n      out:  {e.get('output')}")
    print(f"\n{len(rows)} run(s) matched")
    return rows


if __name__ == "__main__":
    main()
