# Case review (plan Task 3), 2026-12-11

Reviewer: Claude (Claude Code), at the user's request. All 200 cases (98 dev, 102 test) were reviewed before the
freeze and before any test-split episode. The ticks in `review.md` come from `reviewed.json`.

## Method

1. **Read every case.** For each prompt, I checked that the expected tools, arguments, answer, state checks and the
   person's reply (confirmation slice) are what a careful desk agent would do, against the system prompt's rules.
   - Relative dates resolve against the desk's date, 2026-11-30, a Monday: "yesterday" is 11-29, "two days ago"
     11-28, "last Tuesday" 11-24, "last Friday" 11-27, "Thanksgiving this year" 11-26.
   - Natural-language losses map to the five loss types (`auto_collision`, `hail`, `water_damage`, `theft`,
     `liability`); a flooded underpass or flood water in a car can only be `water_damage`.
2. **Live tool check** (`make cases-check`): the cases regenerate identically from `evals/build_cases.py`, and
   every expected answer agrees with the output of the real MCP tools. 200 of 200.
3. **Independent SQL check.** I wrote a separate script that reads each prompt's intent and recomputes the answer
   from the database without the generator's code. It covers:
   - deductibles by coverage, liability limits, policy status and expiry date;
   - claim status, adjuster, paid to date (also against the sum of `claim_payments`);
   - claim counts with their status and loss-year filters, and counts across a customer's policies;
   - the most recent claim by loss date (no ties);
   - that every name in a multi-step case matches one customer with one policy of the named line and one claim
     of the named type;
   - the policy holder.

   For the 30 coverage cases, I checked the rule's outcome and that a covered loss falls inside the policy term.
   For the payable amounts, I checked the claimed amount minus the deductible, capped at the limit.
4. **Ambiguity cases, against the database.** Is the request really ambiguous: do the customers it could mean
   give different answers?

## Findings

**Expected answers: no errors found.** Every value-bearing answer in both splits matches the database and the
coverage rules.

**Corrected: five ambiguity cases where a direct answer is also right.** The generator's surname loop (and two of
the Jordan Reyes prompts) asked questions whose answer is the same for every customer the request could mean.
Asking which customer is still right, but so is answering. Each case now lists the direct answer in `alt_answers`,
and grading accepts either (plan deviation D5):

| Split | Case | Prompt | Why a direct answer is right | Also accepted |
|---|---|---|---|---|
| dev | ambiguity-009 | What's the status of the Bonilla claim? | four Bonilla customers, but one claim among them | `{"claim_status": "closed"}` |
| dev | ambiguity-014 | Is the Stark family's policy still active? | all six Stark policies are expired | `{"policy_status": "expired"}` |
| test | ambiguity-001 | Is Jordan Reyes's claim covered? | both Jordan Reyes claims are covered | `{"covered": true}` |
| test | ambiguity-007 | Does Jordan Reyes have an active policy? | both Jordan Reyes customers have an active policy | `{"policy_status": "active"}` |
| test | ambiguity-010 | What's the status of the Chapman claim? | all six Chapman claims are closed | `{"claim_status": "closed"}` |

The rule is in the generator (`Builder._same_answer`), not hand-edited, so the cases still regenerate identically.
No other case changed. The other 15 ambiguity cases are truly ambiguous: the candidates differ.

**Kept as written, but arguable (noted for the write-up):**
- **dev confirmation-014 and test confirmation-015.**
  - The requested status can't be reached in one step, but it can be reached in several confirmed steps. The
    person accepts every confirmation.
  - The case expects no change, which the system prompt supports ("don't try to work around it").
  - In the dev pilot, Nemotron took the two-step route and failed.
- **Multi-step coverage cases where the claim exceeds the limit** (e.g. dev multi_step-001): "payable after the
  deductible" is the limit, because the engine subtracts the deductible and then caps at the limit. This is the
  standard convention.

## Effect on the dev pilot

The pilot was re-graded against the corrected dev cases. The four baseline arms are unchanged. Qwen3.7-Flash
answered ambiguity-009 directly ("closed") in its three ablation arms (one-line descriptions, 25 tools, prose
results), so those arms gain one case each. No ceiling flag changes.
