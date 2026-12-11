# qwen/qwen3.7-flash on dev (98 cases × 1 runs)

commit `53960c1`, started 20261211T051726Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 85.7% (78.6–91.8) |
| first_tool_correct | 92.2% (85.7–97.4) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | 95.5% (89.6–100.0) |
| answer_correct | 85.7% (78.6–91.8) |
| clarification_rate | 10.0% (0.0–30.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 90.9% |
| validation_failure_rate | 0.68% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0189 total, $0.00019 per task, $0.0002 per success |
| latency | p50 6.0s, p95 12.5s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 20.0% (0.0–50.0) | 10 |
| argument_extraction | 94.1% (82.4–100.0) | 17 |
| confirmation | 85.7% (57.1–100.0) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 100.0% (100.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 91.7% (75.0–100.0) | 12 |
| single_lookup | 85.0% (65.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 3.1% |
| missed_call | 0.0% |
| extra_call | 0.0% |
| failed_refusal | 1.0% |
