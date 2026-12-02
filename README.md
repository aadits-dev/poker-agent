# Poker Hand-History Analyst (CIS 1990 final project, solo)

An agent that answers plain-English questions about poker hand histories. Gemini decides which tools to call;
every number comes from a deterministic tool, not from the model's own arithmetic.

## Setup
```
python3 -m venv .venv && source .venv/bin/activate     # Python 3.11 or newer
pip install -r requirements.txt
python load_hands.py                                    # builds hands.db from data/ (2,966 HandHQ hands + 83 WSOP hands)
export GEMINI_API_KEY=your_key                          # free key: https://aistudio.google.com/apikey  (never commit it)
export GEMINI_MODEL=gemini-3.5-flash                    # optional; this is the default
export F5_MODEL_B=gemini-3.5-flash-lite                 # optional; second model for the F5 comparison (python list_models.py shows what your key can use)
```

## One command to run the agent
```
python agent.py "How many chips in total did Brian Rast win or lose across the WSOP hands?"
```

## One command to run everything
```
./run_all.sh     # core eval, F4 fault cases, F7 speed experiment, F6 attacks, and all reports (several hours on the free tier)
```

## One command to run the evaluation
```
python run_eval.py            # 25 held-out test cases x {agent, baseline}, plus repeats; saved to results/final/
python report.py              # pass rates, intervals, paired comparison, latency, cost, failures -> results/final/report.md
```
Useful extras: `python run_eval.py --set dev --no-repeats` (dev cases, use while changing code), `--retry-errors`
(re-run only runs that failed from API errors), `python run_dev.py --selfcheck` (checks all 30 graders),
`python tests/test_plumbing.py` (stub-model tests of the agent loop and eval path, no API key needed),
`./make_archive.sh` (source archive for Gradescope).

## Features (all approved)
| Feature | Code | Run | Evidence |
|---|---|---|---|
| F4 Planning and error recovery | `agent.py` (plan before first call, replan note after a failure, retry backoff), `faults.py`, `fault_cases.json` | `python run_eval.py --set faults --systems agent,agent_noplan --run-id f4-faults --no-repeats; python report.py --run-id f4-faults` | `results/f4-faults/` |
| F5 MCP server | `mcp_server.py` (5 typed tools, token auth, actionable validation errors, description versions v1/v2), `mcp_client.py`, `mcp_checks.py` | `python mcp_checks.py`; `python run_eval.py --set test --systems agent_mcp --run-id f5-a-v2 --mcp-desc v2 --no-repeats` (see `run_all.sh` for the four runs); `python report_mcp.py` | `results/f5-mcp/`, `results/f5-*/` |
| F6 Safety and security | `security.py` (allowlist, SQL guard with read-only connection and authorizer, data sanitizing, output guard), `run_attacks.py`, `report_attacks.py` | `python run_attacks.py; python report_attacks.py` | `results/f6-attacks/` |
| F7 Observability | traces in every record (`agent.py`), `trace_search.py`, step-type breakdown in `report.py`, `agent_fast` experiment | `python trace_search.py --slowest 5`; `python run_eval.py --set test --systems agent,agent_fast --run-id f7-fast --no-repeats` | `results/final/`, `results/f7-fast/` |

## Data sources (both real, both loaded at runtime into hands.db)
1. **HandHQ hands** from the public PHH dataset (https://github.com/uoftcprg/phh-dataset, MIT license): 3 files,
   2,966 no-limit hold'em hands, obfuscated player ids. Actions only: no winnings, stacks or visible hole cards.
2. **WSOP 2023 Event 43** hands from the same dataset: 83 mixed-game hands, five named public players, with starting
   and finishing stacks, so chip results can be computed. (Licenses: data/LICENSE-phh-dataset.txt.)

## How the pieces connect
| Step | Component | Input | Output | Feeds |
|---|---|---|---|---|
| 1 | Agent (Gemini, max 8 tool calls) | question | a short plan, then tool calls, then the answer | tools |
| 2 | `list_top_players(limit)` | number | `[{player, hands}]` | `compute_stat` |
| 3 | `compute_stat(player, stat)` | HandHQ id; stat = hands, vpip, pfr | value, hands counted | the answer |
| 4 | `wsop_player_summary(player)` | WSOP player name | hands, net chips, biggest win and loss | the answer |
| 5 | `wsop_biggest_swings(direction, limit)` | wins or losses | largest single-hand chip results | the answer |
| 6 | `lookup_hand(hand_id)` | HandHQ hand id | players and actions | the answer (evidence) |
| 7 | `query_hands(sql)` | one SELECT | up to 50 rows, read-only | the answer |

Division of work: tools compute every statistic. The agent plans, chooses and orders tool calls, replans after a failed
step, says when the data cannot answer (for example profit for a HandHQ player), and explains the result.
Stop conditions: at most 8 tool calls per task; API calls retry up to 5 times with growing waits; tool errors go back to
the model instead of crashing the run; the SQL connection is opened read-only, with an authorizer that allows reads only.

Definitions: **VPIP** = % of hands where the player voluntarily called or raised preflop (a big blind checking does not count).
**PFR** = % of hands with a preflop raise. **Net chips** = finishing stack minus starting stack, summed over hands.

## Evaluation protocol
- `dev_cases.json` (5 cases) is used while changing code and prompts. `test_cases.json` (25 cases) is held out: generated once by
  `generate_cases.py` (seed 1990) from the raw files, never edited after seeing results, and never used in prompts or code.
  Expected values come from `ground_truth.py`, which reads the raw files and shares no code with the tools.
- Grading is programmatic (`grading.py`): numbers within a stated tolerance, required names, and a gain/loss direction word for
  chip results; refusal cases must not contain the forbidden figure and must say the question cannot be answered.
  No LLM judge is used, so no judge validation applies.
- One primary run per case per system (temperature 0). Five representative cases are run two more times per system
  (3 total); those repeats are kept out of the pass-rate denominators. Model id, settings, retry policy, library versions
  and git commit are saved in `results/final/config.json`.
- Baseline: a fixed single-shot text-to-SQL pipeline (`baseline.py`) with the same schema and definitions, model, settings and
  token accounting. It is the strongest simple alternative for questions over a database; it is limited to 2 model calls.
- Statistics (`stats.py`, `report.py`): 95% Wilson interval per pass rate; paired counts (both pass, agent only, baseline only,
  both fail) and a 95% paired-bootstrap interval (10,000 resamples of whole case pairs); mean and p95 latency; list-price cost.
- Per-case evidence (answers, scores, tokens, timings, full traces) is in `results/final/records.jsonl`.

## Files
`agent.py` agent loop and tracing · `baseline.py` baseline · `tools.py` tools · `llm.py` shared Gemini client, retries, pacing ·
`load_hands.py` data loader · `ground_truth.py` independent answer key · `grading.py` graders · `generate_cases.py` case generator ·
`run_eval.py` / `report.py` / `stats.py` evaluation · `security.py` / `run_attacks.py` / `report_attacks.py` F6 · `faults.py` F4 · `mcp_server.py` / `mcp_client.py` / `report_mcp.py` F5 · `trace_search.py` F7 · `reuse_runs.py` reuse a system's runs in a comparison · `pricing.json` list prices · `tests/` plumbing tests.

## Credentials
No credentials are stored in this repository. The API key is read from the `GEMINI_API_KEY` environment variable. Traces redact
anything that looks like an API key or email address.
