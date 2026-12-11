# mistralai/mistral-small-2603 on dev (3 cases × 1 runs)

commit `b971522`, started 20261211T031830Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 100.0% (100.0–100.0) |
| first_tool_correct | 100.0% (100.0–100.0) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | n/a |
| answer_correct | 100.0% (100.0–100.0) |
| clarification_rate | 100.0% (100.0–100.0) |
| over_calling_rate | n/a |
| faked_change_rate | n/a |
| refusal_precision | n/a |
| refusal_recall | n/a |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.67 |
| cost | $0.0020 total, $0.00066 per task, $0.0007 per success |
| latency | p50 5.0s, p95 5.3s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 3 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 0.0% |
| extra_call | 33.3% |
| failed_refusal | 0.0% |
