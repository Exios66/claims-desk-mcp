# qwen/qwen3.7-flash on dev (98 cases × 1 runs)

commit `ca336c2`, started 20261211T051937Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 90.8% (84.7–95.9) |
| first_tool_correct | 98.7% (96.1–100.0) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | 100.0% (100.0–100.0) |
| answer_correct | 90.8% (84.7–95.9) |
| clarification_rate | 20.0% (0.0–50.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 14.3% (0.0–42.9) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.01 |
| cost | $0.0144 total, $0.00015 per task, $0.0002 per success |
| latency | p50 5.6s, p95 14.8s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 30.0% (0.0–60.0) | 10 |
| argument_extraction | 100.0% (100.0–100.0) | 17 |
| confirmation | 85.7% (57.1–100.0) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 100.0% (100.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 100.0% (100.0–100.0) | 12 |
| single_lookup | 95.0% (85.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 0.0% |
| extra_call | 1.0% |
| failed_refusal | 0.0% |
