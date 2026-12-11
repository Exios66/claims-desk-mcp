# nvidia/nemotron-3.5-lightning on dev (3 cases × 1 runs)

commit `b971522-dirty`, started 20261211T031936Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 0.0% (0.0–0.0) |
| first_tool_correct | 100.0% (100.0–100.0) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | n/a |
| answer_correct | 0.0% (0.0–0.0) |
| clarification_rate | 0.0% (0.0–0.0) |
| over_calling_rate | n/a |
| faked_change_rate | n/a |
| refusal_precision | n/a |
| refusal_recall | n/a |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0015 total, $0.00049 per task, n/a per success |
| latency | p50 1.8s, p95 2.8s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 0.0% (0.0–0.0) | 3 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 0.0% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |
