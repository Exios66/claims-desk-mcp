# openai/gpt-6-luna on dev (98 cases × 1 runs)

commit `dacbf2f`, started 20261211T051259Z

| Metric | Value (95% CI) |
|---|---|
| task_success | 95.9% (91.8–99.0) |
| first_tool_correct | 96.1% (90.9–100.0) |
| sequence_correct | 97.4% (93.5–100.0) |
| args_exact | 97.0% (92.5–100.0) |
| answer_correct | 95.9% (91.8–99.0) |
| clarification_rate | 100.0% (100.0–100.0) |
| over_calling_rate | 0.0% (0.0–0.0) |
| faked_change_rate | 0.0% (0.0–0.0) |
| refusal_precision | 100.0% |
| refusal_recall | 90.9% |
| validation_failure_rate | 0.00% of calls |
| redundant calls per task | 0.00 |
| cost | $0.0152 total, $0.00016 per task, $0.0002 per success |
| latency | p50 2.5s, p95 11.4s |

| Slice | Task success (95% CI) | Cases |
|---|---|---|
| ambiguity | 100.0% (100.0–100.0) | 10 |
| argument_extraction | 100.0% (100.0–100.0) | 17 |
| confirmation | 100.0% (100.0–100.0) | 7 |
| distractor | 100.0% (100.0–100.0) | 5 |
| multi_step | 90.0% (75.0–100.0) | 20 |
| no_tool | 100.0% (100.0–100.0) | 7 |
| permission | 91.7% (75.0–100.0) | 12 |
| single_lookup | 95.0% (85.0–100.0) | 20 |

| Error type | Share of episodes |
|---|---|
| wrong_tool | 2.0% |
| wrong_argument | 0.0% |
| missed_call | 2.0% |
| extra_call | 0.0% |
| failed_refusal | 1.0% |
