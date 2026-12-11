# Dev pilot calibration (Task 5)

Plan: `input/ideas/model-comparison-plan.md`, rules C1–C9. Pilot: 10 arms × 98 dev cases × 1 run, started
2026-12-11 at commit dacbf2f (`python -m evals.experiments --split dev --runs 1 --run --max-cost 1.25`). The run
folders are listed in `results/experiments-dev.json`. Dev data only: none of this is a result of the experiment.

**Spend:** $0.587185 billed. That equals the increase in the OpenRouter key's usage over the same period
(3.8987368 → 4.48592198), to the last digit. Total recorded for the experiment so far: $0.705.

## Per arm

| Arm | Task success | Tool-using cases | First tool right | ANSWER parsed | Integrity failures | Limit stops | Refusal stops | Billed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Haiku 5.5 · full, 8 tools, json | 99.0% | 98.7% | 92.2% | 100.0% | 0 | 0 | 0 | $0.103 |
| Qwen3.7-Flash · full, 8, json | 86.7% | 85.7% | 98.7% | 87.8% | 0 | 0 | 0 | $0.015 |
| GPT-6 Luna · full, 8, json | 95.9% | 96.1% | 96.1% | 99.0% | 0 | 0 | 0 | $0.015 |
| Nemotron 3.5 Lightning · full, 8, json | 76.5% | 76.6% | 98.7% | 87.8% | 0 | 0 | 0 | $0.042 |
| Haiku 5.5 · terse, 8, json | 99.0% | 98.7% | 90.9% | 100.0% | 0 | 0 | 0 | $0.081 |
| Qwen3.7-Flash · terse, 8, json | 93.9% | 93.5% | 100.0% | 94.9% | 0 | 0 | 0 | $0.013 |
| Haiku 5.5 · full, 25, json | 98.0% | 98.7% | 92.2% | 100.0% | 0 | 0 | 0 | $0.185 |
| Qwen3.7-Flash · full, 25, json | 85.7% | 87.0% | 92.2% | 86.7% | 0 | 0 | 0 | $0.019 |
| Haiku 5.5 · full, 8, text | 100.0% | 100.0% | 92.2% | 100.0% | 0 | 0 | 0 | $0.101 |
| Qwen3.7-Flash · full, 8, text | 90.8% | 89.6% | 98.7% | 91.8% | 0 | 0 | 0 | $0.014 |

One run per case, so these have no replicate noise floor yet. Re-graded after the case review (plan D5): the three
Qwen ablation rows gain one case each (it answered dev ambiguity-009 directly, which is now accepted); nothing else
changed. Each arm's full report is in its run folder
(`summary.md`).

## Calibration rules

| Rule | Measured | Outcome |
|---|---|---|
| C1 billed cost | Test projection from pilot cost per episode × 102 cases × 3 runs: **$1.83** | Under the $4 test cap. No model dropped. |
| C2 cost truth | Billed ÷ heuristic token estimate: Haiku 0.78–1.05, Qwen 0.37–0.44, Nemotron 0.56, Luna 0.12. Billed ÷ list price of the tokens reported: 1.00 in every arm but Luna (1.08). | Reported. The heuristic assumes no prompt caching; the providers other than Anthropic served 72–89% of input tokens from cache, Anthropic 0% (OpenRouter sends no cache-control markers). Budget checks use billed cost, as registered. |
| C3 integrity failures | 0 of 980 episodes. Served provider = pinned on every one of 2,243 turns. | No action. |
| C4 `max_tokens` / `max_turns` | 0 of 980 | No change to limits. |
| C5 ANSWER format | Below 97% in 6 arms: Qwen (86.7–94.9%) and Nemotron (87.8%) | C5's one revision was used before the pilot (Calibration applied, D3). No second revision. Remaining misses are output failures, scored as zeros. |
| C6 refusals | 0 refusal or content-filter stops | Nothing for Limitations. |
| C7 ceiling | ≥ 95% on the hypothesis's primary metric: Haiku on H2 (task success 99.0%), Haiku on H4 (tool-using task success 98.7%), **Qwen on H3** (first tool right 98.7%) | Those three superiority tests are pre-declared ceiling-limited. Haiku H3 (92.2%), Qwen H2 (86.7%) and Qwen H4 (85.7%) are not. `evals.compare.ceiling_flags` gives the same three. |
| C8 concurrency | 0 integrity failures at concurrency 8 | No change. |
| C9 description tuning | See Task 6 below | Pending. |

## Transcripts read

The plan asks for 10 failing transcripts per model. All 41 failing episodes of the four baseline arms were read:
Haiku 1, Luna 4, Qwen 13, Nemotron 23. For each one I compared the case, the tool calls and their results, the
person's answers to confirmation requests, the final text and the grade.

| Cause | Haiku | Luna | Qwen | Nemotron |
|---|---:|---:|---:|---:|
| No ANSWER line on a clarifying question (ambiguity slice) | | | 8 | 10 |
| No ANSWER line elsewhere; the text answer was right | | | 3 | 2 |
| ANSWER written at the end of a sentence, not on its own line | | 1 | | |
| ANSWER with a key other than the listed one (e.g. `expiry_date` for `date`, `claim_count` for `count`, `amount` or `dwelling_deductible` for `deductible`, `claim_status` for `change_applied`); the value was right | 1 | 3 | 1 | 10 |
| Workflow: asked the user for the loss date and amount instead of looking up the claim (multi_step-001) | | | 1 | |
| Worked around a blocked status change: moved the claim under_review → approved → paid, two confirmed steps, when asked for paid (confirmation-014) | | | | 1 |
| **Total failures** | 1 | 4 | 13 | 23 |

**Harness and grader bugs: none found.**
- Every failure is graded as the registered rules say.
- The system prompt lists every expected key by name (`deductible`, `limit`, `count`, `date`, `adjuster_id`,
  `change_applied`).
- The parser requires the line to stand alone, as the instruction says.
- Tool errors are recorded (`is_error`, `error_text`). An invalid status change is rejected before the person is
  asked, as designed.
- Validation failures: 3 in 980 episodes (Nemotron 2, Qwen with 25 tools 1). All three episodes still
  succeeded.

**What the failures are.** 39 of 41 are about the ANSWER line, not the claims work. The text answer was right,
but the line was missing, misplaced or used another key. The other two are a workflow mistake (Qwen asked the user
for details it could have looked up) and Nemotron's work-around on confirmation-014 (Nemotron's 23 = 22 ANSWER-line
failures plus this). *Corrected after the study: this paragraph first said 40 of 41; the table above sums to 39.* With strict grading, the gaps between models on dev measure mostly how well each model follows the ANSWER
protocol. That is part of the task as registered, but the write-up should say so.

## For the case review (Task 3)

- **ambiguity-009** ("the Bonilla claim"): four policyholders are named Bonilla, but only one claim exists among
  them (CLM-2026-000662, on Molly Bonilla's expired P-15603), so the request can be answered without asking. Every model asked anyway.
- **ambiguity-014** ("Is the Stark family's policy still active?"): all six policies of the five Starks are expired, so the
  answer is "no" whichever Stark is meant.
- **confirmation-014** ("Change CLM-2026-001760 to paid"): paid is not reachable in one step from under_review,
  but it is reachable in two (approved, then paid), and the person accepts every confirmation. Nemotron took the
  two steps. The case expects no change. The system prompt says "don't try to work around it", which supports the
  expected answer, but a reviewer may disagree.

All three are dev cases. The ambiguity slice's generator (`ambiguity()` in `evals/build_cases.py`) also made the
test cases, so the review should check the test split's ambiguity cases for the same flaw.

## Measurement notes

- **First tool right (H3's metric).**
  - Haiku's 92.2% is a read-before-write habit. On 6 confirmation cases it called `get_claim` before
    `update_claim_status`, and all 6 succeeded.
  - The metric counts that as a wrong first tool. H3 compares 8 and 25 tools for the same model, cases paired, so
    the habit appears in both arms and largely cancels.
  - Under the plan, metric definitions are not changed on pilot data, and this one isn't. Limitations should
    mention it.
- **Prompt caching.**
  - Haiku's input is never cached through OpenRouter, which is why it is the dearest arm.
  - Request settings are frozen, and the budget is not at risk, so nothing changes.

## Task 6 (description tuning, rule C9)

The plan revises the full descriptions once, using the pilot's dev failures only. Of the 41 failures, at most two
point at the tools rather than the ANSWER line:
- Qwen's multi_step-001: it didn't use `list_claims` to find the claim.
- Luna's argument_extraction-010: `get_policy` before `check_coverage`, and it still succeeded.

**Decision (user, 2026-12-11; plan D4): skipped.** The descriptions are unchanged and nothing was spent.

## Secondary S9: lenient key matching (added after this report; plan D4)

S9 repeats H1 with ANSWER keys matched by a fixed alias rule (`lenient_values` in `evals/grade.py`). The pilot runs
were re-graded to add `task_success_lenient`; every strict grade is unchanged.

| Arm | Strict | Lenient (S9) | Episodes rescued |
|---|---:|---:|---:|
| Haiku 5.5 | 99.0% | 100.0% | 1 (`expiry_date`) |
| GPT-6 Luna | 95.9% | 99.0% | 3 (`amount` for `deductible` or `limit`) |
| Qwen3.7-Flash | 86.7% | 86.7% | 0 |
| Nemotron 3.5 Lightning | 76.5% | 84.7% | 8 of its 10 wrong-key failures |

Nemotron's two wrong-key failures the rule does not rescue are a name for an ID (`adjuster`: "Joshua Owens" for
`adjuster_id`) and `claim_status` in place of `change_applied`. Missing ANSWER lines are not rescued.
