# anthropic/claude-haiku-5.5 on dev (98 cases × 3 runs)

commit `c855fff`, started 20261211T164556Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 100.0% (100.0–100.0) |
| first_tool_correct | 92.2% (85.7–97.4) |
| sequence_correct | 97.4% (93.5–100.0) |
| args_exact | 97.0% (92.5–100.0) |
| answer_correct | 100.0% (100.0–100.0) |
| clarification_rate | 100.0% (100.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.1069 total, $0.00036 per task, $0.0004 per success |
| latency | p50 2.2s, p95 5.4s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 10 |
| argument_extraction | 100.0% (100.0–100.0) | 17 |
| confirmation | 100.0% (100.0–100.0) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 100.0% (100.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 100.0% (100.0–100.0) | 12 |
| single_lookup | 100.0% (100.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 2.0% |
| wrong_argument | 0.0% |
| missed_call | 2.0% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |

Replicate swing (noise floor): 0.0 pts.
