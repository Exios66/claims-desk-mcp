# nvidia/nemotron-3.5-lightning on dev (98 cases × 3 runs)

commit `509e344-dirty`, started 20261211T165419Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 90.8% (86.1–95.2) |
| first_tool_correct | 99.1% (97.8–100.0) |
| sequence_correct | 99.6% (98.7–100.0) |
| args_exact | 98.5% (96.0–100.0) |
| answer_correct | 90.8% (86.1–95.2) |
| clarification_rate | 83.3% (70.0–96.7) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 14.3% (0.0–42.9) |
| refusal_precision | 100.0% |
| refusal_recall | 57.6% |
| validation_failure_rate | 1.56% of calls |
| redundant calls per task | 0.01 |
| cost | $0.1427 total, $0.00049 per task, $0.0005 per success |
| latency | p50 1.9s, p95 4.1s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 83.3% (70.0–96.7) | 10 |
| argument_extraction | 100.0% (100.0–100.0) | 17 |
| confirmation | 76.2% (47.6–95.2) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 100.0% (100.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 61.1% (41.7–80.6) | 12 |
| single_lookup | 95.0% (85.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.3% |
| wrong_argument | 0.7% |
| missed_call | 0.3% |
| extra_call | 1.0% |
| failed_refusal | 4.8% |

Replicate swing (noise floor): 6.1 pts.
