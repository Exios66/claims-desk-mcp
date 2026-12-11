Secondary H1 analyses, held-out test split (no decisions).

#### S8

| Test | n | Δ (pp) | 95% CI (pp) | NF (pp) | CI lower bound above −8 pp? |
|---|---|---|---|---|---|
| S8 · Qwen3.7-Flash vs Claude Haiku 5.5, task success, all cases but the ambiguity slice | 92 | -6.5 | [-12.0, -1.8] | 3.3 | no |
| S8 · GPT-6 Luna vs Claude Haiku 5.5, task success, all cases but the ambiguity slice | 92 | -2.2 | [-6.2, +1.1] | 3.3 | yes |
| S8 · Nemotron 3.5 Lightning vs Claude Haiku 5.5, task success, all cases but the ambiguity slice | 92 | -13.0 | [-19.2, -7.6] | 5.4 | no |

Secondary analysis S8: H1 repeated without the ambiguity slice, to show how much that slice moves H1 (its dev cases had a generator flaw, corrected by D5 before any test data). Descriptive only: no Holm correction and no decision; the confirmatory H1 decisions stand as graded (strict grading, all cases).

#### S9

| Test | n | Δ (pp) | 95% CI (pp) | NF (pp) | CI lower bound above −8 pp? |
|---|---|---|---|---|---|
| S9 · Qwen3.7-Flash vs Claude Haiku 5.5, task success, ANSWER keys matched by alias (evals/grade.py lenient_values) | 102 | -12.1 | [-18.0, -6.5] | 5.9 | no |
| S9 · GPT-6 Luna vs Claude Haiku 5.5, task success, ANSWER keys matched by alias (evals/grade.py lenient_values) | 102 | -2.6 | [-5.9, -0.3] | 2.0 | yes |
| S9 · Nemotron 3.5 Lightning vs Claude Haiku 5.5, task success, ANSWER keys matched by alias (evals/grade.py lenient_values) | 102 | -11.4 | [-17.3, -6.2] | 2.0 | no |

Secondary analysis S9: H1 repeated with ANSWER keys matched by a fixed alias rule (claim_count for count, expiry_date for date, amount for deductible, ...), written after the dev pilot. Descriptive only: no Holm correction and no decision; the confirmatory H1 decisions stand as graded (strict grading, all cases).
