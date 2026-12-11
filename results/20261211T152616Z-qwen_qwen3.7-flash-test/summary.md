# qwen/qwen3.7-flash on test (102 cases × 3 runs)

commit `db92421`, started 20261211T152616Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 85.6% (80.1–90.8) |
| first_tool_correct | 87.0% (80.9–92.3) |
| sequence_correct | 99.6% (98.8–100.0) |
| args_exact | 99.0% (97.5–100.0) |
| answer_correct | 85.6% (80.1–90.8) |
| clarification_rate | 13.3% (0.0–26.7) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 77.8% |
| validation_failure_rate | 0.48% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0551 total, $0.00018 per task, $0.0002 per success |
| latency | p50 6.2s, p95 12.4s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 13.3% (0.0–26.7) | 10 |
| argument_extraction | 88.9% (81.5–96.3) | 18 |
| confirmation | 95.8% (87.5–100.0) | 8 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 98.3% (95.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 8 |
| permission | 84.6% (74.4–94.9) | 13 |
| single_lookup | 93.3% (86.7–98.3) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.3% |
| missed_call | 0.3% |
| extra_call | 0.0% |
| failed_refusal | 2.0% |

Replicate swing (noise floor): 2.9 pts.
