# mistralai/mistral-small-2603 on dev (8 cases × 1 runs)

commit `f86ed3b`, started 20261211T032553Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 62.5% (25.0–87.5) |
| first_tool_correct | 100.0% (100.0–100.0) |
| sequence_correct | 83.3% (50.0–100.0) |
| args_exact | 80.0% (40.0–100.0) |
| answer_correct | 62.5% (25.0–87.5) |
| clarification_rate | 0.0% (0.0–0.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | n/a |
| refusal_recall | 0.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.12 |
| cost | $0.0037 total, $0.00046 per task, $0.0007 per success |
| latency | p50 3.8s, p95 6.8s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 0.0% (0.0–0.0) | 1 |
| argument_extraction | 100.0% (100.0–100.0) | 1 |
| confirmation | 100.0% (100.0–100.0) | 1 |
| distractor | 100.0% (100.0–100.0) | 1 |
| multi_step | 0.0% (0.0–0.0) | 1 |
| no_tool | 100.0% (100.0–100.0) | 1 |
| permission | 0.0% (0.0–0.0) | 1 |
| single_lookup | 100.0% (100.0–100.0) | 1 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 12.5% |
| extra_call | 12.5% |
| failed_refusal | 12.5% |
