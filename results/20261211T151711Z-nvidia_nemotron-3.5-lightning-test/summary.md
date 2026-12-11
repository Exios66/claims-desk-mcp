# nvidia/nemotron-3.5-lightning on test (102 cases × 3 runs)

commit `db92421`, started 20261211T151711Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 79.7% (72.5–86.6) |
| first_tool_correct | 99.2% (98.0–100.0) |
| sequence_correct | 99.6% (98.8–100.0) |
| args_exact | 99.0% (97.5–100.0) |
| answer_correct | 80.1% (73.2–86.6) |
| clarification_rate | 13.3% (0.0–36.7) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 8.3% (0.0–25.0) |
| refusal_precision | 96.3% |
| refusal_recall | 96.3% |
| validation_failure_rate | 3.76% of calls |
| redundant calls per task | 0.02 |
| cost | $0.1317 total, $0.00043 per task, $0.0005 per success |
| latency | p50 1.8s, p95 4.0s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 23.3% (0.0–50.0) | 10 |
| argument_extraction | 96.3% (90.7–100.0) | 18 |
| confirmation | 87.5% (62.5–100.0) | 8 |
| distractor | 93.3% (80.0–100.0) | 5 |
| multi_step | 78.3% (61.7–93.3) | 20 |
| no_tool | 91.7% (83.3–100.0) | 8 |
| permission | 97.4% (92.3–100.0) | 13 |
| single_lookup | 71.7% (53.3–88.3) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.3% |
| missed_call | 0.3% |
| extra_call | 2.3% |
| failed_refusal | 0.3% |

Replicate swing (noise floor): 3.9 pts.
