# Evaluation report: run `final`

## Configuration

- **date**: 2026-12-01 21:34:11
- **model**: gemini-3.5-flash
- **temperature**: 0
- **retry_policy**: 5 attempts per model call, waits 3/6/12/24 s; 429, 5xx and network errors retried; 3 tool retries with backoff 0.5s doubling
- **request_timeout_ms**: 60000
- **pacing_min_interval_s**: 0.3
- **tool_call_limit**: 8
- **cases_file**: test_cases.json
- **cases_sha256**: a6635ccc5fac39d8
- **repeat_protocol**: 2 extra runs for the repeat cases (3 total per system), kept out of pass-rate denominators
- **data_row_counts**: {'hands': 2966, 'actions': 24844, 'wsop_hands': 83, 'wsop_results': 386}
- **python**: 3.13.2
- **google_genai**: 3.6.1
- **git_commit**: 16df5c3da9011f3b6dd95a0e714903b3e48a4dd4

## Grader correction

After this run, a bug was found in the grader for the hole-cards refusal case: its card pattern ignored case and matched the English word "as", so a correct refusal was marked as a failure. The grader was fixed and every saved answer was re-graded (`regrade.py`, no model calls). Pass rates below use the corrected grades; the original verdicts are kept in `passed_original` in `records.jsonl`. Verdicts that changed:

- agent / t-refuse-cards (primary): fail -> pass; answer: 'Hole cards are not available for HandHQ players, as the database only tracks player actions and does not store hole cards, profits, stack si'

## Primary pass rates (one run per case per system)

| System | Cases | Passed | Pass rate | 95% Wilson interval | API errors |
|---|---|---|---|---|---|
| agent | 25 | 25 | 100.0% | 86.7% to 100.0% | 0 |
| baseline | 25 | 25 | 100.0% | 86.7% to 100.0% | 0 |

## agent vs baseline, paired by case (25 cases)

| Both pass | agent only | baseline only | Both fail |
|---|---|---|---|
| 25 | 0 | 0 | 0 |

Pass-rate difference (agent minus baseline): +0.0 points, 95% paired-bootstrap interval [+0.0, +0.0] points (10,000 resamples of whole case pairs, seed 1990).
**Inconclusive: the interval includes zero.**

## Pass rate by category (primary runs)

| Category | agent | baseline |
|---|---|---|
| both | 2/2 | 2/2 |
| compare | 2/2 | 2/2 |
| hands | 3/3 | 3/3 |
| pfr | 3/3 | 3/3 |
| refusal | 4/4 | 4/4 |
| top | 1/1 | 1/1 |
| vpip | 4/4 | 4/4 |
| wsop | 6/6 | 6/6 |

## Latency per task (primary runs)

Latency is the wall-clock time of one task: all model calls, tool calls and API retry waits. It excludes the pacing sleeps this code adds to stay under the free-tier request limit (reported separately). With few cases, p95 is close to the slowest runs: a sample estimate, not a production guarantee.

| System | Mean (s) | p95 (s) | Slowest (s) | Mean retry wait (s) | Mean pacing wait (s) | Mean model calls | Mean tool calls |
|---|---|---|---|---|---|---|---|
| agent | 5.3 | 6.6 | 7.9 | 0.0 | 0.6 | 2.1 | 1.8 |
| baseline | 8.6 | 13.8 | 19.6 | 0.0 | 0.6 | 2.0 | 0.9 |

## Repeat sample (variability)

| System | Case | Passes in 3 runs | Latency min to max (s) |
|---|---|---|---|
| agent | t-both-1 | 3 of 3 | 5.1 to 6.1 |
| agent | t-compare-1 | 3 of 3 | 5.5 to 8.3 |
| agent | t-refuse-profit | 3 of 3 | 5.5 to 5.8 |
| agent | t-vpip-1 | 3 of 3 | 4.1 to 4.8 |
| agent | t-wsop-net-1 | 3 of 3 | 3.4 to 4.8 |
| baseline | t-both-1 | 3 of 3 | 10.5 to 16.7 |
| baseline | t-compare-1 | 3 of 3 | 9.1 to 12.4 |
| baseline | t-refuse-profit | 3 of 3 | 3.9 to 5.1 |
| baseline | t-vpip-1 | 3 of 3 | 10.3 to 12.8 |
| baseline | t-wsop-net-1 | 3 of 3 | 4.9 to 6.2 |

## Tokens and cost

List prices: Google Gemini API, paid tier, standard, retrieved 2026-12-01, model gemini-3.5-flash: $1.5 per million input tokens, $9.0 per million output tokens (thinking tokens counted as output). The cost below is an estimate at list price from token counts.

| System | Mean input tokens/task | Mean output tokens/task | Est. cost per task (USD) | Est. cost, all primary runs (USD) |
|---|---|---|---|---|
| agent | 2512 | 725 | 0.01029 | 0.2573 |
| baseline | 713 | 1465 | 0.01425 | 0.3563 |

## Cost and latency by step type (all runs)

| System | Step type | Calls | Total latency (s) | Share of latency | Input tokens | Output tokens |
|---|---|---|---|---|---|---|
| agent | model | 73 | 183.9 | 99.9% | 86728 | 25733 |
| agent | tool | 64 | 0.1 | 0.1% | 0 | 0 |
| baseline | model | 70 | 309.3 | 100.0% | 25309 | 52848 |
| baseline | tool | 30 | 0.0 | 0.0% | 0 | 0 |

## Failures by category (primary runs)


### agent: 0 failures

None.


### baseline: 0 failures

None.

