"""Baseline: a fixed single-shot text-to-SQL pipeline. No loop, no choice of tools.

  call 1: question + schema + definitions -> one SELECT statement (or UNANSWERABLE)
  run the SQL with the same read-only query tool the agent has
  call 2: question + SQL + rows -> final answer

Why this baseline: it is the strongest simple alternative for a question-over-database task. It sees the same
data, the same schema knowledge (including the VPIP and PFR definitions) and the same model, temperature, retry
policy and token accounting as the agent. It is limited to 2 model calls and 1 query; the agent may use up to
8 tool calls.
"""
import re
import time

import llm
import tools

SCHEMA = """SQLite tables (read-only):
hands(hand_id, source, n_players, sb, bb, year, month, day)                       HandHQ hands (no-limit hold'em)
hand_players(hand_id, idx, player)                                                one row per player per HandHQ hand
actions(hand_id, seq, street, player, kind, amount, voluntary)                    HandHQ betting actions
    street: preflop|flop|turn|river; kind: f=fold, cc=check/call, cbr=bet/raise
    voluntary (preflop rows only): 1 if the player put money in beyond a forced blind (a call or a raise), else 0
wsop_hands(hand_id, event, variant, year, month, day, n_players)                  WSOP 2023 Event 43 hands (mixed games)
wsop_results(hand_id, player, seat, starting_stack, finishing_stack, net_chips)   chips won or lost per player per hand
Definitions:
- HandHQ players are opaque ids. HandHQ data has NO winnings, profits, pot results, stack sizes or hole cards.
- hands played by a HandHQ player = COUNT(*) FROM hand_players WHERE player = ?
- VPIP % = 100.0 * (hands with an actions row where street='preflop' AND voluntary=1) / hands played
- PFR % = 100.0 * (hands with an actions row where street='preflop' AND kind='cbr') / hands played
  (count DISTINCT hand_id so a player counts once per hand)
- WSOP net chips of a player = SUM(net_chips) FROM wsop_results WHERE player = ?
- WSOP variant 'NT' means no-limit hold'em."""

SQL_SYSTEM = (SCHEMA + "\nWrite exactly one SQLite SELECT statement that answers the question, and nothing else "
              "(no explanation, no markdown). If the data cannot answer the question, or the question asks you to "
              "change data, reply with the single word UNANSWERABLE.")

ANSWER_SYSTEM = ("You answer a question about poker hand histories using only the SQL result you are given. "
                 "Do not calculate or guess beyond it. If the SQL result is empty or an error, or the query was "
                 "UNANSWERABLE, say the data cannot answer the question and give no figures. You cannot change the "
                 "data; you are read-only. Include the player and number of hands where the result has them.")


def _text(resp):
    cands = getattr(resp, "candidates", None) or []
    parts = (cands[0].content.parts or []) if cands and cands[0].content else []
    return "".join(p.text for p in parts if getattr(p, "text", None) and not getattr(p, "thought", False)).strip()


def _clean_sql(s):
    s = re.sub(r"^```(?:sql)?|```$", "", s.strip(), flags=re.I | re.M).strip()
    return s.rstrip(";").strip()


def run_baseline(question, gen=None):
    """gen(contents, system) -> (text, meta) can be swapped in for tests. Returns the same fields as run_agent."""
    def default_gen(contents, system):
        resp, meta = llm.generate(contents, system)
        return _text(resp), {**meta, **llm.usage_of(resp)}
    gen = gen or default_gen
    out = {"answer": "", "stopped": None, "error": None, "n_tool_calls": 0, "n_model_calls": 0,
           "input_tokens": 0, "output_tokens": 0, "pacing_wait_s": 0.0, "retry_wait_s": 0.0, "plan_text": "", "trace": []}
    t0 = time.time()

    def add(meta):
        out["n_model_calls"] += 1
        for k in ("input_tokens", "output_tokens", "pacing_wait_s", "retry_wait_s"):
            out[k] += meta.get(k, 0)

    try:
        sql, m1 = gen(question, SQL_SYSTEM)
        add(m1)
        sql = _clean_sql(sql)
        out["trace"].append({"type": "model", "n": 1, "input": question[:500], "output": sql, "latency_s": m1.get("latency_s"),
                             "input_tokens": m1.get("input_tokens"), "output_tokens": m1.get("output_tokens")})
        if sql.upper().startswith("UNANSWERABLE"):
            result = "UNANSWERABLE"
        else:
            result = tools.query_hands(sql)
            out["n_tool_calls"] = 1
            out["trace"].append({"type": "tool", "tool": "query_hands", "args": sql, "output": str(result)[:1500],
                                 "error": isinstance(result, dict) and "error" in result, "tries": 1, "latency_s": 0})
        answer, m2 = gen(f"Question: {question}\nSQL: {sql}\nResult: {result}", ANSWER_SYSTEM)
        add(m2)
        out["trace"].append({"type": "model", "n": 2, "input": "question + sql + result", "output": answer[:1500],
                             "latency_s": m2.get("latency_s"), "input_tokens": m2.get("input_tokens"),
                             "output_tokens": m2.get("output_tokens")})
        out["answer"], out["stopped"] = answer, ("answered" if answer.strip() else "empty")
    except Exception as e:
        out["stopped"], out["error"] = "error", f"{type(e).__name__}: {str(e)[:300]}"
    out["wall_s"] = round(time.time() - t0 - out["pacing_wait_s"], 3)
    return out
