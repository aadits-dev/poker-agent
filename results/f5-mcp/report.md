# F5 evaluation: tool calls through the MCP server

Same agent, same core test cases, tools served by `mcp_server.py` and called through `mcp_client.py`. Columns are model x tool-description version (v1 terse, v2 revised). Tool-call success = share of tool calls that returned no error.

| Run | Model | Descriptions | Tasks | Passed | Pass rate | 95% Wilson | Tool calls | Tool calls without error | Tool-call success |
|---|---|---|---|---|---|---|---|---|---|
| A_v1 | gemini-3.5-flash | v1 | 25 | 25 | 100.0% | 86.7% to 100.0% | 43 | 41 | 95.3% |
| B_v1 | gemini-3.6-flash | v1 | 25 | 25 | 100.0% | 86.7% to 100.0% | 45 | 43 | 95.6% |
| A_v2 | gemini-3.5-flash | v2 | 25 | 25 | 100.0% | 86.7% to 100.0% | 31 | 30 | 96.8% |
| B_v2 | gemini-3.6-flash | v2 | 25 | 25 | 100.0% | 86.7% to 100.0% | 30 | 29 | 96.7% |

## Description revision: before (v1) vs after (v2)

### A_v2 vs A_v1 (25 cases)

| Both pass | A_v2 only | A_v1 only | Both fail |
|---|---|---|---|
| 25 | 0 | 0 | 0 |

Difference (A_v2 minus A_v1): +0.0 points, 95% paired-bootstrap interval [+0.0, +0.0] (10,000 resamples). **Inconclusive: the interval includes zero.**

### B_v2 vs B_v1 (25 cases)

| Both pass | B_v2 only | B_v1 only | Both fail |
|---|---|---|---|
| 25 | 0 | 0 | 0 |

Difference (B_v2 minus B_v1): +0.0 points, 95% paired-bootstrap interval [+0.0, +0.0] (10,000 resamples). **Inconclusive: the interval includes zero.**

## Two models (revised descriptions)

### A_v2 vs B_v2 (25 cases)

| Both pass | A_v2 only | B_v2 only | Both fail |
|---|---|---|---|
| 25 | 0 | 0 | 0 |

Difference (A_v2 minus B_v2): +0.0 points, 95% paired-bootstrap interval [+0.0, +0.0] (10,000 resamples). **Inconclusive: the interval includes zero.**

## Failures per run

