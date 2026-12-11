# anthropic/claude-haiku-5.5 on test (102 cases × 3 runs)

commit `db92421`, started 20261211T150931Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 99.0% (97.4–100.0) |
| first_tool_correct | 91.5% (85.4–97.6) |
| sequence_correct | 100.0% (100.0–100.0) |
| args_exact | 100.0% (100.0–100.0) |
| answer_correct | 99.0% (97.4–100.0) |
| clarification_rate | 100.0% (100.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.3110 total, $0.00102 per task, $0.0010 per success |
| latency | p50 2.5s, p95 4.7s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 10 |
| argument_extraction | 100.0% (100.0–100.0) | 18 |
| confirmation | 100.0% (100.0–100.0) | 8 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 100.0% (100.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 8 |
| permission | 100.0% (100.0–100.0) | 13 |
| single_lookup | 95.0% (86.7–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.0% |
| missed_call | 0.0% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |

Replicate swing (noise floor): 2.0 pts.
