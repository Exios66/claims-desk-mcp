# openai/gpt-6-luna on test (102 cases × 3 runs)

commit `db92421`, started 20261211T151529Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 97.1% (93.8–99.3) |
| first_tool_correct | 94.3% (89.8–98.0) |
| sequence_correct | 97.6% (93.9–100.0) |
| args_exact | 97.0% (92.4–100.0) |
| answer_correct | 97.1% (93.8–99.3) |
| clarification_rate | 100.0% (100.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0370 total, $0.00012 per task, $0.0001 per success |
| latency | p50 2.2s, p95 5.3s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 10 |
| argument_extraction | 87.0% (70.4–100.0) | 18 |
| confirmation | 95.8% (87.5–100.0) | 8 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 100.0% (100.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 8 |
| permission | 100.0% (100.0–100.0) | 13 |
| single_lookup | 98.3% (95.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.3% |
| wrong_argument | 0.0% |
| missed_call | 2.0% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |

Replicate swing (noise floor): 2.9 pts.
