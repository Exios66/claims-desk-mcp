# qwen/qwen3.7-flash on dev (98 cases × 3 runs)

commit `509e344-dirty`, started 20261211T170119Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 97.3% (94.9–99.3) |
| first_tool_correct | 95.2% (90.5–98.7) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | 98.5% (96.0–100.0) |
| answer_correct | 97.3% (94.9–99.3) |
| clarification_rate | 90.0% (70.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 96.8% |
| refusal_recall | 90.9% |
| validation_failure_rate | 0.69% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0582 total, $0.00020 per task, $0.0002 per success |
| latency | p50 6.0s, p95 12.8s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 10 |
| argument_extraction | 100.0% (100.0–100.0) | 17 |
| confirmation | 76.2% (52.4–95.2) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 100.0% (100.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 91.7% (83.3–100.0) | 12 |
| single_lookup | 100.0% (100.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 1.0% |
| missed_call | 0.0% |
| extra_call | 0.0% |
| failed_refusal | 1.0% |

Replicate swing (noise floor): 3.1 pts.
