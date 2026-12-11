# qwen/qwen3.7-flash on test (102 cases × 3 runs)

commit `db92421`, started 20261211T151119Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 85.3% (79.1–91.2) |
| first_tool_correct | 93.5% (89.0–97.6) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | 99.5% (98.5–100.0) |
| answer_correct | 85.9% (80.1–91.8) |
| clarification_rate | 16.7% (0.0–33.3) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 96.3% |
| validation_failure_rate | 0.73% of calls |
| redundant calls per task | 0.01 |
| cost | $0.0425 total, $0.00014 per task, $0.0002 per success |
| latency | p50 5.7s, p95 12.6s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 20.0% (0.0–40.0) | 10 |
| argument_extraction | 94.4% (85.2–100.0) | 18 |
| confirmation | 79.2% (50.0–95.8) | 8 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 96.7% (91.7–100.0) | 20 |
| no_tool | 91.7% (75.0–100.0) | 8 |
| permission | 97.4% (92.3–100.0) | 13 |
| single_lookup | 86.7% (71.7–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.3% |
| missed_call | 0.0% |
| extra_call | 0.7% |
| failed_refusal | 0.3% |

Replicate swing (noise floor): 5.9 pts.
