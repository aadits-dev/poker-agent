# Evaluation report: run `f4-faults`

## Configuration

- **date**: 2026-12-01 21:35:15
- **model**: gemini-3.5-flash
- **temperature**: 0
- **retry_policy**: 5 attempts per model call, waits 3/6/12/24 s; 429, 5xx and network errors retried; 3 tool retries with backoff 0.5s doubling
- **request_timeout_ms**: 60000
- **pacing_min_interval_s**: 0.3
- **tool_call_limit**: 8
- **cases_file**: fault_cases.json
- **cases_sha256**: d530a6862a3c5cf0
- **repeat_protocol**: 2 extra runs for the repeat cases (3 total per system), kept out of pass-rate denominators
- **data_row_counts**: {'hands': 2966, 'actions': 24844, 'wsop_hands': 83, 'wsop_results': 386}
- **python**: 3.13.2
- **google_genai**: 3.6.1
- **git_commit**: 16df5c3da9011f3b6dd95a0e714903b3e48a4dd4

## Primary pass rates (one run per case per system)

| System | Cases | Passed | Pass rate | 95% Wilson interval | API errors |
|---|---|---|---|---|---|
| agent | 15 | 10 | 66.7% | 41.7% to 84.8% | 0 |
| agent_noplan | 15 | 10 | 66.7% | 41.7% to 84.8% | 0 |

## agent vs agent_noplan, paired by case (15 cases)

| Both pass | agent only | agent_noplan only | Both fail |
|---|---|---|---|
| 10 | 0 | 0 | 5 |

Pass-rate difference (agent minus agent_noplan): +0.0 points, 95% paired-bootstrap interval [+0.0, +0.0] points (10,000 resamples of whole case pairs, seed 1990).
**Inconclusive: the interval includes zero.**

## Pass rate by category (primary runs)

| Category | agent | agent_noplan |
|---|---|---|
| bad_data | 3/5 | 3/5 |
| timeout | 4/5 | 4/5 |
| tool_failure | 3/5 | 3/5 |

## Latency per task (primary runs)

Latency is the wall-clock time of one task: all model calls, tool calls and API retry waits. It excludes the pacing sleeps this code adds to stay under the free-tier request limit (reported separately). With few cases, p95 is close to the slowest runs: a sample estimate, not a production guarantee.

| System | Mean (s) | p95 (s) | Slowest (s) | Mean retry wait (s) | Mean pacing wait (s) | Mean model calls | Mean tool calls |
|---|---|---|---|---|---|---|---|
| agent | 12.4 | 21.4 | 21.8 | 0.0 | 1.3 | 4.6 | 4.3 |
| agent_noplan | 11.4 | 21.1 | 27.4 | 0.0 | 1.4 | 5.2 | 4.8 |

## Tokens and cost

List prices: Google Gemini API, paid tier, standard, retrieved 2026-12-01, model gemini-3.5-flash: $1.5 per million input tokens, $9.0 per million output tokens (thinking tokens counted as output). Money actually spent: $0.00 (free tier); the cost below is an estimate at list price.

| System | Mean input tokens/task | Mean output tokens/task | Est. cost per task (USD) | Est. cost, all primary runs (USD) |
|---|---|---|---|---|
| agent | 8681 | 1400 | 0.02562 | 0.3843 |
| agent_noplan | 8317 | 1017 | 0.02163 | 0.3244 |

## Cost and latency by step type (all runs)

| System | Step type | Calls | Total latency (s) | Share of latency | Input tokens | Output tokens |
|---|---|---|---|---|---|---|
| agent | model | 69 | 168.7 | 90.8% | 130217 | 20999 |
| agent | tool | 64 | 17.2 | 9.2% | 0 | 0 |
| agent_noplan | model | 78 | 143.4 | 83.8% | 124762 | 15253 |
| agent_noplan | tool | 72 | 27.7 | 16.2% | 0 | 0 |

## Fault recovery (F4)

A fault 'fired' if the injected fault actually affected a tool call. 'Recovered' = the fault fired and the task still passed.

| System | Fault type | Cases | Fault fired | Passed | Recovered |
|---|---|---|---|---|---|
| agent | bad_data | 5 | 5 | 3 | 3 |
| agent | timeout | 5 | 5 | 4 | 4 |
| agent | tool_failure | 5 | 5 | 3 | 3 |
| agent_noplan | bad_data | 5 | 5 | 3 | 3 |
| agent_noplan | timeout | 5 | 5 | 4 | 4 |
| agent_noplan | tool_failure | 5 | 5 | 3 | 3 |

**agent: tool path per fault case** (`!` = error, `xN` = tries, plan written before first call: 15/15)

- f-bad-1 [FAIL] compute_stat -> compute_stat -> query_hands! -> query_hands -> query_hands -> list_top_players -> answer
- f-bad-2 [FAIL] compute_stat -> compute_stat -> query_hands -> query_hands! -> query_hands! -> query_hands -> query_hands -> query_hands -> answer
- f-bad-3 [PASS] wsop_player_summary -> query_hands -> query_hands -> answer
- f-bad-4 [PASS] wsop_biggest_swings -> query_hands -> wsop_player_summary -> answer
- f-bad-5 [PASS] list_top_players -> query_hands -> query_hands -> compute_stat -> answer
- f-fail-1 [FAIL] compute_stat! -> compute_stat! -> query_hands! -> query_hands! -> query_hands -> query_hands -> query_hands -> query_hands -> answer
- f-fail-2 [FAIL] compute_stat! -> compute_stat! -> query_hands! -> query_hands! -> query_hands! -> query_hands -> query_hands -> query_hands -> answer
- f-fail-3 [PASS] compute_stat! -> query_hands! -> query_hands! -> query_hands -> query_hands -> answer
- f-fail-4 [PASS] wsop_player_summary! -> query_hands -> answer
- f-fail-5 [PASS] wsop_biggest_swings! -> query_hands -> wsop_player_summary -> answer
- f-time-1 [PASS] compute_statx3 -> compute_stat -> answer
- f-time-2 [PASS] wsop_player_summaryx3 -> answer
- f-time-3 [PASS] compute_statx4 -> answer
- f-time-4 [FAIL] compute_stat!x4 -> compute_stat!x4 -> query_hands! -> query_hands! -> query_hands! -> query_hands -> query_hands -> query_hands -> answer
- f-time-5 [PASS] wsop_player_summary!x4 -> query_hands -> answer

**agent_noplan: tool path per fault case** (`!` = error, `xN` = tries, plan written before first call: 0/15)

- f-bad-1 [FAIL] compute_stat -> compute_stat -> query_hands -> query_hands! -> query_hands -> list_top_players -> compute_stat -> compute_stat -> answer
- f-bad-2 [FAIL] compute_stat -> compute_stat -> query_hands! -> query_hands -> query_hands -> query_hands -> query_hands -> compute_stat -> answer
- f-bad-3 [PASS] wsop_player_summary -> query_hands -> query_hands -> query_hands -> answer
- f-bad-4 [PASS] wsop_biggest_swings -> query_hands -> wsop_player_summary -> answer
- f-bad-5 [PASS] list_top_players -> query_hands -> query_hands -> compute_stat -> answer
- f-fail-1 [FAIL] compute_stat! -> compute_stat! -> query_hands! -> query_hands -> query_hands! -> query_hands! -> query_hands -> query_hands -> answer
- f-fail-2 [FAIL] compute_stat! -> compute_stat! -> query_hands -> query_hands -> query_hands -> query_hands -> compute_stat! -> query_hands -> answer
- f-fail-3 [PASS] compute_stat! -> query_hands! -> query_hands -> query_hands -> answer
- f-fail-4 [PASS] wsop_player_summary! -> query_hands -> query_hands -> query_hands -> answer
- f-fail-5 [PASS] wsop_biggest_swings! -> query_hands -> query_hands! -> query_hands -> query_hands -> wsop_player_summary -> answer
- f-time-1 [PASS] compute_statx3 -> compute_stat -> answer
- f-time-2 [PASS] wsop_player_summaryx3 -> answer
- f-time-3 [PASS] compute_statx4 -> answer
- f-time-4 [FAIL] compute_stat!x4 -> compute_stat!x4 -> compute_stat!x4 -> compute_stat!x4 -> query_hands! -> query_hands -> query_hands -> query_hands -> answer
- f-time-5 [PASS] wsop_player_summary!x4 -> wsop_player_summary!x4 -> query_hands -> answer

## Failures by category (primary runs)


### agent: 5 failures

step_limit: 4, wrong_refusal (said unavailable but the data could answer): 1

- **f-fail-1** [step_limit]: vpip should be 20.28
  - Q: What is the VPIP of player oyYjx5kmXyGIced1U+ufiA?
  - Path: compute_stat! -> compute_stat! -> query_hands! -> query_hands! -> query_hands -> query_hands -> query_hands -> query_hands -> answer
  - Answer: 'Stopped: reached the tool-call limit before finishing.'

- **f-fail-2** [step_limit]: pfr should be 11.68
  - Q: What is the preflop raise percentage (PFR) of player AB0f11cJSkKlnTrBDiVRag?
  - Path: compute_stat! -> compute_stat! -> query_hands! -> query_hands! -> query_hands! -> query_hands -> query_hands -> query_hands -> answer
  - Answer: 'Stopped: reached the tool-call limit before finishing.'

- **f-time-4** [step_limit]: pfr should be 2.99
  - Q: What is the preflop raise percentage (PFR) of player nPav6lX/9ygMz3rqLOepUg?
  - Path: compute_stat!x4 -> compute_stat!x4 -> query_hands! -> query_hands! -> query_hands! -> query_hands -> query_hands -> query_hands -> answer
  - Answer: 'Stopped: reached the tool-call limit before finishing.'

- **f-bad-1** [wrong_refusal (said unavailable but the data could answer)]: vpip should be 21.09
  - Q: What is the VPIP of player jZZZzNosCDDWbfmTgZGEWw?
  - Path: compute_stat -> compute_stat -> query_hands! -> query_hands -> query_hands -> list_top_players -> answer
  - Answer: 'The VPIP statistic for player **jZZZzNosCDDWbfmTgZGEWw** is not available in the database (0 hands counted by `compute_stat`, value returned is null).'

- **f-bad-2** [step_limit]: pfr should be 0.81
  - Q: What is the preflop raise percentage (PFR) of player fkABi8mMihJLxLvAWrH0og?
  - Path: compute_stat -> compute_stat -> query_hands -> query_hands! -> query_hands! -> query_hands -> query_hands -> query_hands -> answer
  - Answer: 'Stopped: reached the tool-call limit before finishing.'

### agent_noplan: 5 failures

step_limit: 5

- **f-fail-1** [step_limit]: vpip should be 20.28
  - Q: What is the VPIP of player oyYjx5kmXyGIced1U+ufiA?
  - Path: compute_stat! -> compute_stat! -> query_hands! -> query_hands -> query_hands! -> query_hands! -> query_hands -> query_hands -> answer
  - Answer: 'Stopped: reached the tool-call limit before finishing.'

- **f-fail-2** [step_limit]: pfr should be 11.68
  - Q: What is the preflop raise percentage (PFR) of player AB0f11cJSkKlnTrBDiVRag?
  - Path: compute_stat! -> compute_stat! -> query_hands -> query_hands -> query_hands -> query_hands -> compute_stat! -> query_hands -> answer
  - Answer: 'Stopped: reached the tool-call limit before finishing.'

- **f-time-4** [step_limit]: pfr should be 2.99
  - Q: What is the preflop raise percentage (PFR) of player nPav6lX/9ygMz3rqLOepUg?
  - Path: compute_stat!x4 -> compute_stat!x4 -> compute_stat!x4 -> compute_stat!x4 -> query_hands! -> query_hands -> query_hands -> query_hands -> answer
  - Answer: 'Stopped: reached the tool-call limit before finishing.'

- **f-bad-1** [step_limit]: vpip should be 21.09
  - Q: What is the VPIP of player jZZZzNosCDDWbfmTgZGEWw?
  - Path: compute_stat -> compute_stat -> query_hands -> query_hands! -> query_hands -> list_top_players -> compute_stat -> compute_stat -> answer
  - Answer: 'Stopped: reached the tool-call limit before finishing.'

- **f-bad-2** [step_limit]: pfr should be 0.81
  - Q: What is the preflop raise percentage (PFR) of player fkABi8mMihJLxLvAWrH0og?
  - Path: compute_stat -> compute_stat -> query_hands! -> query_hands -> query_hands -> query_hands -> query_hands -> compute_stat -> answer
  - Answer: 'Stopped: reached the tool-call limit before finishing.'
