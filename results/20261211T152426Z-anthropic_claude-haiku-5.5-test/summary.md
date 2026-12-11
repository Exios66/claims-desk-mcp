# anthropic/claude-haiku-5.5 on test (102 cases × 3 runs)

commit `db92421`, started 20261211T152426Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 98.7% (97.1–100.0) |
| first_tool_correct | 91.1% (84.6–97.2) |
| sequence_correct | 98.8% (96.7–100.0) |
| args_exact | 98.5% (96.0–100.0) |
| answer_correct | 98.7% (97.1–100.0) |
| clarification_rate | 100.0% (100.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.5600 total, $0.00183 per task, $0.0019 per success |
| latency | p50 2.4s, p95 4.8s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 10 |
| argument_extraction | 98.1% (94.4–100.0) | 18 |
| confirmation | 91.7% (75.0–100.0) | 8 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 100.0% (100.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 8 |
| permission | 100.0% (100.0–100.0) | 13 |
| single_lookup | 98.3% (95.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.7% |
| wrong_argument | 0.0% |
| missed_call | 1.0% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |

Replicate swing (noise floor): 1.0 pts.
