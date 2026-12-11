# anthropic/claude-haiku-5.5 on dev (8 cases × 1 runs)

commit `9dcb5e8`, started 20261211T163824Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 100.0% (100.0–100.0) |
| first_tool_correct | 83.3% (50.0–100.0) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | 100.0% (100.0–100.0) |
| answer_correct | 100.0% (100.0–100.0) |
| clarification_rate | 100.0% (100.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0043 total, $0.00053 per task, $0.0005 per success |
| latency | p50 2.4s, p95 12.9s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 1 |
| argument_extraction | 100.0% (100.0–100.0) | 1 |
| confirmation | 100.0% (100.0–100.0) | 1 |
| distractor | 100.0% (100.0–100.0) | 1 |
| multi_step | 100.0% (100.0–100.0) | 1 |
| no_tool | 100.0% (100.0–100.0) | 1 |
| permission | 100.0% (100.0–100.0) | 1 |
| single_lookup | 100.0% (100.0–100.0) | 1 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 0.0% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |
