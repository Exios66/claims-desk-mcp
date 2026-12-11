# anthropic/claude-haiku-5.5 on dev (98 cases × 1 runs)

commit `66dd5ff`, started 20261211T051421Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 99.0% (96.9–100.0) |
| first_tool_correct | 90.9% (84.4–97.4) |
| sequence_correct | 96.1% (92.2–100.0) |
| args_exact | 95.5% (89.6–100.0) |
| answer_correct | 99.0% (96.9–100.0) |
| clarification_rate | 100.0% (100.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0805 total, $0.00082 per task, $0.0008 per success |
| latency | p50 3.0s, p95 6.9s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 10 |
| argument_extraction | 100.0% (100.0–100.0) | 17 |
| confirmation | 85.7% (57.1–100.0) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 100.0% (100.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 100.0% (100.0–100.0) | 12 |
| single_lookup | 100.0% (100.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 3.1% |
| wrong_argument | 0.0% |
| missed_call | 3.1% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |
