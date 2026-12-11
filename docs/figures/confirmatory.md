Confirmatory tests, held-out test split (pre-registered in input/ideas/model-comparison-plan.md).

| Test | Model | n | Δ (pp) | 95% CI (pp) | NF (pp) | p (Holm) | Decision |
|---|---|--:|--:|--:|--:|--:|---|
| H1 | Qwen3.7-Flash vs Claude Haiku 5.5 | 102 | -13.7 | [-20.3, -7.5] | 5.9 | 0.002 (0.004) | **inferior** |
| H1 | GPT-6 Luna vs Claude Haiku 5.5 | 102 | -2.0 | [-5.6, +1.3] | 2.9 | 1.000 (1.000) | **non-inferior** |
| H1 | Nemotron 3.5 Lightning vs Claude Haiku 5.5 | 102 | -19.3 | [-26.1, -13.1] | 3.9 | <0.001 (<0.001) | **inferior** |
| H2 | Claude Haiku 5.5 | 102 | +0.7 | [-1.3, +3.3] | 2.0 | 1.000 (1.000) | **ceiling-limited**<br><small>ceiling: dev pilot 99.0%</small> |
| H2 | Qwen3.7-Flash | 102 | -2.3 | [-6.2, +1.3] | 5.9 | 0.688 (1.000) | **refuted** |
| H3 | Claude Haiku 5.5 | 82 | +0.4 | [+0.0, +1.2] | 1.2 | 1.000 (1.000) | **refuted** |
| H3 | Qwen3.7-Flash | 82 | +6.5 | [+1.6, +11.8] | 4.9 | 0.267 (0.534) | **ceiling-limited**<br><small>ceiling: dev pilot 98.7%</small> |
| H4 | Claude Haiku 5.5 | 82 | -0.8 | [-2.9, +0.8] | 2.4 | 1.000 (1.000) | **ceiling-limited**<br><small>ceiling: dev pilot 98.7%</small> |
| H4 | Qwen3.7-Flash | 82 | -0.4 | [-3.7, +2.9] | 6.1 | 1.000 (1.000) | **refuted** |

What each Δ measures — H1: task success, all cases, candidate minus the reference; H2: task success, all cases, full minus one-line descriptions; H3: first tool right, tool-using cases, 8 minus 25 tools; H4: task success, tool-using cases, JSON minus prose results. In every case the arm predicted better comes first; Δ is in percentage points of per-case success. CI: paired percentile bootstrap, 2000 resamples, seed 42. p: exact McNemar on majority pass/fail, with the Holm-adjusted value (within each family) in brackets. NF: noise floor. H1 non-inferiority margin −8 pp; H2–H4 smallest effect of interest +5 pp.
