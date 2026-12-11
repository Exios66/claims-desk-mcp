# Post-study mini-pilot, 2026-12-11

A check of the post-study fixes (case study, "After the study: fixing the weak points") on live models, run with
the user's approval after the registered study. Dev split only. Every run is tagged `diag-v2`, so none is ever
reused as pilot or test data. Not part of the confirmatory analysis.

**What ran.** The 8 dev cases of the original diagnostics (one per slice: ambiguity-009, argument_extraction-001,
confirmation-002, distractor-001, multi_step-001, no_tool-001, permission-001, single_lookup-002), 1 run each,
through the 10 configurations of the experiment: the 4 roster models at baseline and the 6 ablation arms (Qwen and
Haiku). Both fixes were on: `--answer-repair` and `--prompt-cache`, with the defined-key prompt and the new refusal
wording. The three models dropped before the freeze (D3) are no longer in the roster and were not run.

**Spend:** $0.035264 billed, 80 episodes, no integrity failures. The log is in `results/console/2026-12-11-diag-v2.log`.

## Task success on the same 8 cases

"v1" is the dev pilot (`results/experiments-dev.json`), which ran the frozen v1 prompt on all 98 dev cases. It is
restricted here to the same 8 cases. The original diagnostic runs are not the comparison, because they predate the
C5 revision of the instruction.

| Arm | v1 pilot | Fixed | First reply only | Repaired |
|---|---:|---:|---:|---:|
| Haiku 5.5 · full, 8 tools, json | 8/8 | 8/8 | 8 | 0 |
| Qwen3.7-Flash · full, 8, json | 6/8 | 8/8 | 8 | 0 |
| GPT-6 Luna · full, 8, json | 8/8 | 8/8 | 7 | 1 |
| Nemotron 3.5 Lightning · full, 8, json | 7/8 | 7/8 | 5 | 3 |
| Qwen · terse, 8, json | 8/8 | 8/8 | 8 | 0 |
| Qwen · full, 25, json | 8/8 | 8/8 | 8 | 0 |
| Qwen · full, 8, text | 8/8 | 8/8 | 7 | 1 |
| Haiku · terse, 8, json | 8/8 | 8/8 | 8 | 0 |
| Haiku · full, 25, json | 8/8 | 8/8 | 8 | 0 |
| Haiku · full, 8, text | 8/8 | 8/8 | 8 | 0 |
| **All** | **77/80** | **79/80** | **75** | **5** |

"First reply only" scores the same episodes as if there had been no repair (`task_success_first_reply`).

## What the fixes did

- **Answer repair worked as designed in all 5 cases where it fired.** Each repair request came back as a line
  alone, with no tool calls. Four turned a right reply into a pass:
  - Nemotron: the deductible lookup (500) and the coverage question (covered).
  - Qwen, with prose results: a clarifying question, repaired to `needs_clarification`.
  - Luna: a refusal whose line sat at the end of a sentence instead of on its own line.

  The fifth (Nemotron, ambiguity-009) asked a clarifying question but repaired to `ANSWER: {}`, so it still fails.
  The repair records what the model says; it does not supply the answer.
- **The first-reply score fell, 77 → 75.** This is one run per case, and a difference of two episodes is within
  run-to-run variation; the dev pilot has no replicate noise floor. The repair raised the score above v1 even so.
- **Defined keys.** No episode used a wrong key. The v1 pilot had none on these 8 cases either, so this sample
  doesn't test the fix. In the original diagnostics, Nemotron used `collision_deductible` on distractor-001.
- **Refusal wording.** Not exercised: none of these cases asks for a forbidden status change. The case that showed
  the work-around (dev confirmation-014, test confirmation-015) is not among the 8.
- **Prompt caching.** Haiku's input went from 0% cached to 67% cached, and 25% was cache writes. Cost per episode
  fell from $0.00124 to $0.00068 (−45%). Cache writes cost 1.25× and come at the start of each run, so a short run
  overstates them. Over a full run the cost should come down further, toward the estimate of about $0.0003.

## Costs of the other models

The other models cost more per episode than in the v1 pilot:

| Model | v1 pilot | Fixed |
|---|---:|---:|
| Qwen | $0.00016 | $0.00020 |
| Nemotron | $0.00040 | $0.00056 |
| Luna | $0.00015 | $0.00033 |

There are three reasons:

- **A new prompt makes a cold cache.** Cached input fell from 78–87% to 50–59%. The v1 pilot's 98-case runs kept
  their caches warm.
- **Luna's endpoint reported cache writes:** 44% of its input. These are recorded now, so they appear.
- **The repair adds model calls,** and the key definitions add about 150 tokens to every turn: about 4% more input.

## Limits of this check

- It is 8 cases with 1 run each. It shows that the fixes work on live models and do no visible harm; it does not
  measure their size.
- Measuring the size needs the full dev split, with 3 runs to get a noise floor, and a confirmation case that
  invites the chained work-around.
- A confirmatory claim needs new held-out cases (see the case study).
