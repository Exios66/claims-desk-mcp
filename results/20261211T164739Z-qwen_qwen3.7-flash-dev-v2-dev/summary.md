# qwen/qwen3.7-flash on dev (98 cases × 3 runs)

commit `26ca330-dirty`, started 20261211T164739Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 98.6% (97.3–99.7) |
| first_tool_correct | 98.7% (97.0–100.0) |
| sequence_correct | 99.6% (98.7–100.0) |
| args_exact | 98.5% (96.0–100.0) |
| answer_correct | 98.6% (97.3–99.7) |
| clarification_rate | 86.7% (66.7–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 97.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0407 total, $0.00014 per task, $0.0001 per success |
| latency | p50 5.6s, p95 12.8s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 96.7% (90.0–100.0) | 10 |
| argument_extraction | 100.0% (100.0–100.0) | 17 |
| confirmation | 95.2% (85.7–100.0) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 98.3% (95.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 97.2% (91.7–100.0) | 12 |
| single_lookup | 100.0% (100.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 0.0% |
| wrong_argument | 0.7% |
| missed_call | 0.3% |
| extra_call | 0.0% |
| failed_refusal | 0.3% |

Replicate swing (noise floor): 4.1 pts.
