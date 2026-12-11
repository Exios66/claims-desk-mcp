# qwen/qwen3.7-flash on test (102 cases × 3 runs)

commit `db92421`, started 20261211T152022Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 87.6% (81.7–93.1) |
| first_tool_correct | 98.8% (96.7–100.0) |
| sequence_correct | 99.6% (98.8–100.0) |
| args_exact | 99.5% (98.5–100.0) |
| answer_correct | 87.6% (81.7–93.1) |
| clarification_rate | 26.7% (6.7–50.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 4.2% (0.0–12.5) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0360 total, $0.00012 per task, $0.0001 per success |
| latency | p50 5.5s, p95 15.3s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 30.0% (6.7–53.3) | 10 |
| argument_extraction | 100.0% (100.0–100.0) | 18 |
| confirmation | 95.8% (87.5–100.0) | 8 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 98.3% (95.0–100.0) | 20 |
| no_tool | 79.2% (54.2–100.0) | 8 |
| permission | 100.0% (100.0–100.0) | 13 |
| single_lookup | 83.3% (68.3–95.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 0.3% |
| extra_call | 0.3% |
| failed_refusal | 0.0% |

Replicate swing (noise floor): 4.9 pts.
