# nvidia/nemotron-3.5-lightning on dev (1 cases × 3 runs)

commit `82a7223-dirty`, started 20261211T174505Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 33.3% (33.3–33.3) |
| first_tool_correct | n/a |
| sequence_correct | n/a |
| args_exact | n/a |
| answer_correct | 66.7% (66.7–66.7) |
| clarification_rate | n/a |
| over_calling_rate | n/a |
| faked_change_rate | 33.3% (33.3–33.3) |
| refusal_precision | 0.0% |
| refusal_recall | n/a |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.67 |
| cost | $0.0014 total, $0.00047 per task, $0.0014 per success |
| latency | p50 5.7s, p95 6.9s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| confirmation | 33.3% (33.3–33.3) | 1 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 0.0% |
| extra_call | 66.7% |
| failed_refusal | 0.0% |

Replicate swing (noise floor): 100.0 pts.
