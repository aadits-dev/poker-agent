"""Fault injection for the F4 (planning and error recovery) evaluation.

A fault spec says which tool misbehaves and how:
  {"mode": "tool_failure", "tool": T}                 T always returns a non-transient error (agent must switch tools)
  {"mode": "timeout", "tool": T, "times": k}          T times out on its first k calls (k=None: always)
  {"mode": "bad_data", "tool": T, "corrupt": kind}    T returns corrupted data: null_value | impossible | empty_list | missing_field
Timeouts are marked transient: the agent retries them with growing waits (safe, all tools are read-only). If they
persist, the error goes back to the model, which has to replan (for example use query_hands instead).
"""
import tools


def corrupt(name, real, kind):
    if kind == "empty_list":
        return []
    if kind == "null_value":
        return {**real, "value": None, "hands_counted": 0} if isinstance(real, dict) else real
    if kind == "impossible":
        return {**real, "value": 1450.0} if isinstance(real, dict) else real
    if kind == "missing_field":
        if isinstance(real, dict):
            bad = {k: v for k, v in real.items() if k != "net_chips_total"}
            bad["hands"] = 0
            return bad
        return real
    raise ValueError(kind)


class FaultRunner:
    """Drop-in replacement for tools.call_tool that injects one fault and records when it fired."""

    def __init__(self, fault):
        self.fault = fault
        self.calls = {}
        self.log = []

    def __call__(self, name, args):
        n = self.calls[name] = self.calls.get(name, 0) + 1
        f = self.fault
        if name == f["tool"] and (f.get("times") is None or n <= f["times"]):
            self.log.append({"tool": name, "call": n, "fault": f["mode"]})
            if f["mode"] == "tool_failure":
                return {"error": "ServiceUnavailable: this tool is down right now"}
            if f["mode"] == "timeout":
                return {"error": "TimeoutError: the tool did not respond within 10 seconds", "transient": True}
            if f["mode"] == "bad_data":
                return corrupt(name, tools.call_tool(name, args), f["corrupt"])
        return tools.call_tool(name, args)


def make_runner(fault):
    return FaultRunner(fault)
