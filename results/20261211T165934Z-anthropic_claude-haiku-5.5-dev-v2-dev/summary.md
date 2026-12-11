# anthropic/claude-haiku-5.5 on dev (98 cases × 3 runs)

commit `509e344-dirty`, started 20261211T165934Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 99.3% (98.3–100.0) |
| first_tool_correct | 91.8% (85.3–97.4) |
| sequence_correct | 96.5% (92.6–99.6) |
| args_exact | 94.5% (89.1–99.0) |
| answer_correct | 99.3% (98.3–100.0) |
| clarification_rate | 100.0% (100.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 100.0% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0985 total, $0.00034 per task, $0.0003 per success |
| latency | p50 2.3s, p95 5.3s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 10 |
| argument_extraction | 98.0% (94.1–100.0) | 17 |
| confirmation | 95.2% (85.7–100.0) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 100.0% (100.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 100.0% (100.0–100.0) | 12 |
| single_lookup | 100.0% (100.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 2.4% |
| wrong_argument | 1.0% |
| missed_call | 2.7% |
| extra_call | 0.0% |
| failed_refusal | 0.0% |

Replicate swing (noise floor): 1.0 pts.
