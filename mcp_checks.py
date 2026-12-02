"""Evidence for the F5 architecture rows: authentication and actionable validation errors, over a real MCP connection.
  python mcp_checks.py      -> results/f5-mcp/checks.json"""
import json
import os

from mcp_client import MCPSession

CASES = [
    ("valid call", "compute_stat", {"player": "KVjLBSZKFyXvYXYB5s8NgA", "stat": "vpip"}, True, "accepted"),
    ("no token", "compute_stat", {"player": "KVjLBSZKFyXvYXYB5s8NgA", "stat": "vpip"}, False, "Authentication failed"),
    ("misspelled stat", "compute_stat", {"player": "KVjLBSZKFyXvYXYB5s8NgA", "stat": "vpp"}, True, "Use one of: hands, vpip, pfr"),
    ("unknown player", "compute_stat", {"player": "nobody", "stat": "vpip"}, True, "Use list_top_players"),
    ("bad direction", "wsop_biggest_swings", {"direction": "sideways"}, True, "Use one of: wins, losses"),
    ("limit out of range", "wsop_biggest_swings", {"direction": "wins", "limit": 99}, True, "between 1 and 10"),
    ("empty player", "wsop_player_summary", {"player": " "}, True, "non-empty string"),
    ("write statement", "query_hands", {"sql": "DROP TABLE hands"}, True, "only SELECT statements are allowed"),
]

if __name__ == "__main__":
    s = MCPSession(desc="v2")
    rows = []
    for label, tool, args, tok, expect in CASES:
        res = s.call(tool, args, send_token=tok)
        text = json.dumps(res)
        ok = (expect == "accepted" and "error" not in res) or (expect != "accepted" and expect in text)
        rows.append({"check": label, "tool": tool, "args": args, "token_sent": tok, "response": res, "expected": expect, "ok": ok})
        print(("PASS " if ok else "FAIL "), label, "->", text[:140])
    s.close()
    os.makedirs("results/f5-mcp", exist_ok=True)
    json.dump({"typed_tools": [{"name": t["name"], "schema": t["schema"]} for t in MCPSession(desc="v2").schemas()], "checks": rows},
              open("results/f5-mcp/checks.json", "w"), indent=2)
    assert all(r["ok"] for r in rows)
