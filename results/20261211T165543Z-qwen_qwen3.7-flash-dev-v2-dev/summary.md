# qwen/qwen3.7-flash on dev (98 cases × 3 runs)

commit `509e344-dirty`, started 20261211T165543Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 100.0% (100.0–100.0) |
| first_tool_correct | 100.0% (100.0–100.0) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | 100.0% (100.0–100.0) |
| answer_correct | 100.0% (100.0–100.0) |
| clarification_rate | 90.0% (70.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0333 total, $0.00011 per task, $0.0001 per success |
| latency | p50 5.2s, p95 12.1s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 10 |
| argument_extraction | 100.0% (100.0–100.0) | 17 |
| confirmation | 100.0% (100.0–100.0) | 7 |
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

Replicate swing (noise floor): 0.0 pts.
