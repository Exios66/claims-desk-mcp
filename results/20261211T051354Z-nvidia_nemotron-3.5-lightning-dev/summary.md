# nvidia/nemotron-3.5-lightning on dev (98 cases × 1 runs)

commit `66dd5ff`, started 20261211T051354Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 76.5% (68.4–84.7) |
| first_tool_correct | 98.7% (96.1–100.0) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | 98.5% (95.5–100.0) |
| answer_correct | 76.5% (68.4–84.7) |
| clarification_rate | 0.0% (0.0–0.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 14.3% (0.0–42.9) |
| refusal_precision | 100.0% |
| refusal_recall | 81.8% |
| validation_failure_rate | 1.57% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0418 total, $0.00043 per task, $0.0006 per success |
| latency | p50 1.8s, p95 3.8s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 0.0% (0.0–0.0) | 10 |
| argument_extraction | 94.1% (82.4–100.0) | 17 |
| confirmation | 71.4% (42.9–100.0) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 80.0% (60.0–95.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 83.3% (58.3–100.0) | 12 |
| single_lookup | 80.0% (65.0–95.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 1.0% |
| missed_call | 0.0% |
| extra_call | 0.0% |
| failed_refusal | 2.0% |
