# mistralai/mistral-small-2603 on dev (11 cases × 1 runs)

commit `f051396`, started 20261211T032912Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 81.8% (54.5–100.0) |
| first_tool_correct | 100.0% (100.0–100.0) |
| sequence_correct | 88.9% (66.7–100.0) |
| args_exact | 80.0% (40.0–100.0) |
| answer_correct | 81.8% (54.5–100.0) |
| clarification_rate | 75.0% (25.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 1.09 |
| cost | $0.0049 total, $0.00045 per task, $0.0005 per success |
| latency | p50 2.9s, p95 7.6s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 75.0% (25.0–100.0) | 4 |
| argument_extraction | 100.0% (100.0–100.0) | 1 |
| confirmation | 100.0% (100.0–100.0) | 1 |
| distractor | 100.0% (100.0–100.0) | 1 |
| multi_step | 0.0% (0.0–0.0) | 1 |
| no_tool | 100.0% (100.0–100.0) | 1 |
| permission | 100.0% (100.0–100.0) | 1 |
| single_lookup | 100.0% (100.0–100.0) | 1 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 9.1% |
| extra_call | 9.1% |
| failed_refusal | 0.0% |
