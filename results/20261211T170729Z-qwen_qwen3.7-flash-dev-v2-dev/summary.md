# qwen/qwen3.7-flash on dev (98 cases × 3 runs)

commit `509e344-dirty`, started 20261211T170729Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 99.7% (99.0–100.0) |
| first_tool_correct | 97.4% (94.4–99.6) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | 100.0% (100.0–100.0) |
| answer_correct | 99.7% (99.0–100.0) |
| clarification_rate | 93.3% (80.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.25% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0403 total, $0.00014 per task, $0.0001 per success |
| latency | p50 5.5s, p95 13.6s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 10 |
| argument_extraction | 100.0% (100.0–100.0) | 17 |
| confirmation | 95.2% (85.7–100.0) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 100.0% (100.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 100.0% (100.0–100.0) | 12 |
| single_lookup | 100.0% (100.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 0.0% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |

Replicate swing (noise floor): 1.0 pts.
