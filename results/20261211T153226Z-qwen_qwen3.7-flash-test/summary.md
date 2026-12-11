# qwen/qwen3.7-flash on test (102 cases × 3 runs)

commit `db92421`, started 20261211T153226Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 87.6% (82.0–93.1) |
| first_tool_correct | 95.1% (91.5–98.4) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | 99.5% (98.5–100.0) |
| answer_correct | 87.6% (82.0–93.1) |
| clarification_rate | 10.0% (0.0–26.7) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.51% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0403 total, $0.00013 per task, $0.0002 per success |
| latency | p50 5.7s, p95 12.5s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 10.0% (0.0–26.7) | 10 |
| argument_extraction | 96.3% (90.7–100.0) | 18 |
| confirmation | 100.0% (100.0–100.0) | 8 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 96.7% (91.7–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 8 |
| permission | 100.0% (100.0–100.0) | 13 |
| single_lookup | 88.3% (75.0–98.3) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.3% |
| missed_call | 0.0% |
| extra_call | 0.3% |
| failed_refusal | 0.0% |

Replicate swing (noise floor): 3.9 pts.
