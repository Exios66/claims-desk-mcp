# qwen/qwen3.7-flash on dev (8 cases × 1 runs)

commit `f86ed3b`, started 20261211T032601Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 87.5% (62.5–100.0) |
| first_tool_correct | 100.0% (100.0–100.0) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | 100.0% (100.0–100.0) |
| answer_correct | 87.5% (62.5–100.0) |
| clarification_rate | 0.0% (0.0–0.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0013 total, $0.00016 per task, $0.0002 per success |
| latency | p50 7.0s, p95 14.4s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 0.0% (0.0–0.0) | 1 |
| argument_extraction | 100.0% (100.0–100.0) | 1 |
| confirmation | 100.0% (100.0–100.0) | 1 |
| distractor | 100.0% (100.0–100.0) | 1 |
| multi_step | 100.0% (100.0–100.0) | 1 |
| no_tool | 100.0% (100.0–100.0) | 1 |
| permission | 100.0% (100.0–100.0) | 1 |
| single_lookup | 100.0% (100.0–100.0) | 1 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 0.0% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |
