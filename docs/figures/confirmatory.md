Confirmatory tests, held-out test split (pre-registered in input/ideas/model-comparison-plan.md).

| Test | n | Δ (pp) | 95% CI (pp) | NF (pp) | p | Holm p | Decision | Note |
|---|---|---|---|---|---|---|---|---|
| H1 · Qwen3.7-Flash vs Claude Haiku 5.5, task success | 102 | -13.7 | [-20.3, -7.5] | 5.9 | 0.002 | 0.004 | **inferior** |  |
| H1 · GPT-6 Luna vs Claude Haiku 5.5, task success | 102 | -2.0 | [-5.6, +1.3] | 2.9 | 1.000 | 1.000 | **non-inferior** |  |
| H1 · Nemotron 3.5 Lightning vs Claude Haiku 5.5, task success | 102 | -19.3 | [-26.1, -13.1] | 3.9 | 0.000 | 0.000 | **inferior** |  |
| H2 · Claude Haiku 5.5: task success, all cases | 102 | +0.7 | [-1.3, +3.3] | 2.0 | 1.000 | 1.000 | **ceiling-limited** | ceiling: dev pilot 99.0% |
| H2 · Qwen3.7-Flash: task success, all cases | 102 | -2.3 | [-6.2, +1.3] | 5.9 | 0.688 | 1.000 | **refuted** |  |
| H3 · Claude Haiku 5.5: first tool right, tool-using cases | 82 | +0.4 | [+0.0, +1.2] | 1.2 | 1.000 | 1.000 | **refuted** |  |
| H3 · Qwen3.7-Flash: first tool right, tool-using cases | 82 | +6.5 | [+1.6, +11.8] | 4.9 | 0.267 | 0.534 | **ceiling-limited** | ceiling: dev pilot 98.7% |
| H4 · Claude Haiku 5.5: task success, tool-using cases | 82 | -0.8 | [-2.9, +0.8] | 2.4 | 1.000 | 1.000 | **ceiling-limited** | ceiling: dev pilot 98.7% |
| H4 · Qwen3.7-Flash: task success, tool-using cases | 82 | -0.4 | [-3.7, +2.9] | 6.1 | 1.000 | 1.000 | **refuted** |  |

Δ is the arm predicted better (H1: the candidate) minus the other, in percentage points of per-case success. CI: paired percentile bootstrap, 2000 resamples, seed 42. p: exact McNemar on majority pass/fail; Holm within each family. NF: noise floor. H1 non-inferiority margin −8 pp; H2–H4 smallest effect of interest +5 pp.
