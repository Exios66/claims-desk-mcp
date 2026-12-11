# Pre-pilot diagnostics, 2026-12-11

Run before more spend is authorized, to check that everything works end to end
(input/ideas/model-comparison-plan.md, after Task 4). Dev split only. Every run is tagged `smoke`, `diag`, `diag-c5`
or `diag-c5b`, so none is ever reused as pilot data. The committed system prompt was not changed.

**Spend:** $0.1177 billed in all. The runs under `results/` recorded $0.117655. The rest is a $0.000025 DeepSeek
probe made with curl. This matches the key's usage to the cent once OpenRouter's counter caught up (it lags a few
minutes). 172 sampled calls match OpenRouter's generation records on cost, provider, model, tokens and reasoning
tokens. The key has $7.85 left of its $11 limit.

## What works

- **Every arm runs.** The mini-pilot took one dev case from each of the 8 slices through 13 arms: 7 models at
  baseline, plus the 6 ablation arms for Qwen3.7-Flash and Haiku 5.5. There were no integrity failures, and the
  served provider equalled the pinned one on every turn.
- **Cost is the billed figure.** The recorded cost truth is 1.000 (rule C2).
- **Reasoning is applied.** Reasoning tokens are recorded, and are non-zero for the reasoning models.
- **Caching is uneven, which affects cost only.** Prompt caching happens automatically for Qwen and Nemotron. Haiku
  through OpenRouter caches nothing.
- **Sound in this sample:** grading, the per-slice metrics, the ablation switches (terse descriptions, 25 tools,
  prose results), resume bookkeeping, and the summary fields.

## Problems found, with root causes

### 1. DeepSeek V4.1 Flash: every request refused (404)

- **Cause:** the account's OpenRouter privacy setting excludes providers that train on paid requests, and
  DeepSeek's first-party endpoint is one of them.
- **Evidence:**
  - the pinned request reproduces the 404 every time, with that reason;
  - the identical request pinned to `google-vertex/global` succeeds, served by Google at the same list price
    ($0.30 / $1.20).
- **Needs:** the user's decision (re-pin, drop, or change the account setting).

### 2. Nemotron 3.5 Lightning: pinned endpoint withdrawn

- **Cause:** DeepInfra now serves this model only at fp4.
- **Done:** re-pinned to `coreweave/bf16` by rule C3, and logged in the plan. It now passes.

### 3. Missing or invalid ANSWER lines

There are two separate causes.

**3a. Format: unquoted keys, or no line on refusals and general answers.**
- Examples: Gemma wrote `ANSWER: {deductible: 500}` (5 of 8 cases); Mistral left the line off a refusal; Qwen left
  it off a no-tool answer.
- **Cause:** the instruction shows only a placeholder (`ANSWER: {...}`) and never a concrete valid line.
- **Tested:** the revised instruction below, run on 11 cases per model. Parse rate before → after:

  | Model | Before | After |
  |---|---|---|
  | Gemma | 6/11 | 11/11 |
  | Mistral | 10/11 | 11/11 |
  | Haiku (control) | 11/11 | 11/11 |
  | Qwen | 8/11 | 8/11 |
  | Nemotron | 8/11 | 7/11 |

  - Revised wording: *End every reply with one final line in exactly this form, for automated grading. This
    includes replies that ask a clarifying question, decline, or answer without using tools: `ANSWER: {...}` where
    `{...}` is a valid JSON object, with double-quoted keys, for example `ANSWER: {"claim_status": "closed"}`. Use
    whichever of these keys apply (leave out the rest): ...*
  - This is the candidate for rule C5's one revision.

**3b. Model behaviour: Qwen and Nemotron leave the line off when they end on a clarifying question.**
- Their substance is right: they ask which customer is meant, which is the correct move.
- Not a parsing problem: "ANSWER" appears nowhere in their text.
- **Fix attempt 1:** the revised instruction. Missing in 3 of 3 cases (Qwen) and 4 of 4 (Nemotron).
- **Fix attempt 2:** the revision plus a reminder at the end of the user's message. Qwen still missed 3 of 4 and
  Nemotron 2 of 4. The control model, Haiku, wrote the line in 4 of 4.
- Prompt wording doesn't fix it, so I've stopped iterating on it.
- **Exposure:** the ambiguity slice is 10 of the 102 test cases, 8 of them tool-using. Under the registered rule
  ("output failures are scored as failures"), these two models lose most of those cases on format. That biases H1
  against them and caps their H2–H4 arms. The bias falls on both arms of each within-model comparison, so it mostly
  cancels there.
- **Needs:** the user's decision on how to treat it, before the freeze.

### 4. Case flaw: dev case ambiguity-009 (Task 3 material)

- **The case:** "What's the status of the Bonilla claim?" expects a clarifying question.
- **The flaw:** four customers are named Bonilla, but only one Bonilla claim exists (CLM-2026-000662, closed), so
  the question has exactly one answer. The models that searched and answered "closed" were right.
- **Cause:** the case builder (`evals/build_cases.py`, `ambiguity()`) treats a shared surname as ambiguous without
  checking that the object asked about (a claim, or a policy) is ambiguous too.
- **Arguable:** dev case ambiguity-014 ("Is the Stark family's policy still active?"). Every Stark policy is
  expired, so "no" is right whichever Stark is meant.
- **Test split:** its six surname cases are unaffected; each has several matching claims or policies.

## Not changed

These are left for the user: the committed system prompt, the cases, and the roster for DeepSeek. The hypothesis
tests applied their prompt changes at run time from scripts outside the repository.
