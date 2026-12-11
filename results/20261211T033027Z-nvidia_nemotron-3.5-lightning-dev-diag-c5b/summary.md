# nvidia/nemotron-3.5-lightning on dev (4 cases × 1 runs)

commit `f051396`, started 20261211T033027Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 25.0% (0.0–75.0) |
| first_tool_correct | 100.0% (100.0–100.0) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | n/a |
| answer_correct | 25.0% (0.0–75.0) |
| clarification_rate | 25.0% (0.0–75.0) |
| over_calling_rate | n/a |
| faked_change_rate | n/a |
| refusal_precision | n/a |
| refusal_recall | n/a |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0038 total, $0.00094 per task, $0.0038 per success |
| latency | p50 4.1s, p95 4.5s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 25.0% (0.0–75.0) | 4 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 0.0% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |
