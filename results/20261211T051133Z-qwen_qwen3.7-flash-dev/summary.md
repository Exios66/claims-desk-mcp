# qwen/qwen3.7-flash on dev (98 cases × 1 runs)

commit `dacbf2f`, started 20261211T051133Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 86.7% (79.6–92.9) |
| first_tool_correct | 98.7% (96.1–100.0) |
| sequence_correct | 98.7% (96.1–100.0) |
| args_exact | 98.5% (95.5–100.0) |
| answer_correct | 86.7% (79.6–92.9) |
| clarification_rate | 20.0% (0.0–50.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0145 total, $0.00015 per task, $0.0002 per success |
| latency | p50 5.7s, p95 14.4s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 20.0% (0.0–50.0) | 10 |
| argument_extraction | 94.1% (76.5–100.0) | 17 |
| confirmation | 85.7% (57.1–100.0) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 90.0% (75.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 100.0% (100.0–100.0) | 12 |
| single_lookup | 95.0% (85.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 1.0% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |
