---
title: "Claims-desk tool-use eval: cost-effective models via OpenRouter, and three ablations"
type: plan
created: 2026-12-07
updated: 2026-12-11
status: pre-registered   # signed off 2026-12-07 (Q1–Q4 below); roster and caps revised by D3, 2026-12-11
author: mixed
methodology: quantitative
design: "docs/eval.md, evals/experiments.py, docs/case-study.qmd; statistics and record-keeping ported from mailroom-dojo (see Deviations Log D0, D1)"
freeze:
  git_tag: prereg-v1
  git_commit: db9242123faa8f2d8f681acd626b053290f3c2e9
  test_cases_sha256: acb0a240720da79ecbbd9c550e3341fc0c4dcdb3724b6de25dbe2c43e24acdd2
  dev_cases_sha256: 3322dd68c3a7f8c8f06b83510e05cd00a837445d6776f16b1f5704cab96d3af4
  prereg_yaml_sha256: 438ab4214dc89b25243d0bfb20e062a278f226e036f81960ed39d96c7fe203cd
  models_yaml_sha256: 35c65df53acbfd879421bedbb4124ed7ebada9c7025f3f62855aa63938efb5dc
  note: "tag made locally; this session's git proxy refuses tag pushes, so the commit above is the reference"
---

# Claims-desk tool-use eval: research plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `research-superpowers:executing-research-plan` to run this plan
> task by task. Tasks use checkbox (`- [ ]`) syntax.

**Research question:** On a realistic system-of-record MCP server, can low-cost models served through OpenRouter
match a Claude reference model (Claude Haiku 5.5) on tool-use success, and how much do tool descriptions, toolbox
size and result format change that success?

**Hypotheses (pre-registered, immutable once `status: pre-registered`):** H1–H4 under
[Confirmatory hypotheses](#confirmatory-hypotheses).

**Falsification criteria:** the decision rules under [Decision rules](#decision-rules), applied per test.

**Stop criterion:** fixed sample. Each confirmatory arm runs all 102 test cases × 3 runs once. No optional stopping,
and no extra runs or cases after any test-split result is seen. An episode lost to an API or harness error is
re-attempted until it completes; that re-attempts the same episode and adds no sample.

**Method:** Each episode runs the real MCP server in memory on a fresh database copy, with a manual tool-use loop.
Every model is reached through OpenRouter's OpenAI-compatible API, pinned to one provider. Grading is
deterministic code only: no LLM judge (see D1). Arms answer the same cases, so they are compared with paired
statistics ported from mailroom-dojo (`statistics/paired.py`). Each comparison gets a paired percentile bootstrap of
the per-case difference and an exact McNemar test on per-case pass/fail flips. The noise floor comes from the three
replicate runs.

**Output target:** case study (`docs/case-study.qmd`, Results and Limitations). **Language:** en.
**Budget:** hard cap **$7 total, billed** (OpenRouter's reported cost, not a token estimate). Projected spend about
$3.4, measured on dev; see [Budget](#budget). (Was $20 cap, ≈ $10 planned, before deviation D3.)

---

## Calibration before spend

Every decision that doesn't need live data is settled at sign-off, so that after the freeze the only changes are the
ones the spend itself reveals.

1. **Frozen at sign-off:** hypotheses, model roster and pinned providers, primary metrics, unit of analysis, tests,
   decision thresholds, exclusion rules, sample size and request settings. All numbers live in one registry,
   `evals/prereg.yaml`, each with a `reason`. This follows mailroom-dojo's threshold registry
   (`config/thresholds.yaml`).
2. **Calibration parameters only spend can reveal:** C1–C9 below, each with an update rule written now. They are
   measured on the **dev split only**, applied by rule, and frozen at the `prereg-v1` tag before any test episode
   runs.
3. **Anything found after the freeze** is a deviation, logged below; any result it touches is reported as
   exploratory.

### Power, computed before data

Simulated minimum detectable effect (80% power) for a paired difference in per-case success, with 3 runs per case
and Beta-distributed case difficulty:

| Comparison set | Cases | Baseline 60% | Baseline 80% | Baseline 90% |
|---|---:|---:|---:|---:|
| All test cases | 102 | 9.0 pp | 7.4 pp | 5.5 pp |
| Tool-using test cases | 82 | 10.1 pp | 8.2 pp | 6.1 pp |
| multi_step slice only | 20 | 19.8 pp | 16.0 pp | 11.7 pp |

Two consequences:

- **H4's primary metric uses all 82 tool-using cases** (confirmed at sign-off), because the multi-step slice alone can
  only detect effects of about 16–20 pp.
- **H1's non-inferiority margin is set to what 102 cases can resolve.** The 95% CI half-width at an 80% baseline is
  about 5 pp. If two models are truly equal, a −2 pp margin (mailroom-dojo's cost-change margin) would be met about
  11% of the time, −5 pp about 47%, and **−8 pp about 86%**. The plan uses −8 pp (sign-off question Q2).

Differences smaller than these come out *inconclusive*. The case study says so, rather than reading them as "no
difference".

## Model roster (pinned; recorded in `evals/models.yaml`)

Pinning rule, frozen: use the model's own provider when OpenRouter offers one with tool support, otherwise the
highest-precision provider (bf16 before fp8; never fp4 or int4). Send `allow_fallbacks: false` and
`require_parameters: true`. Use dated model IDs only, never a `~…-latest` alias. Prices below are OpenRouter list
prices for the pinned endpoint (USD per million tokens, read 2026-12-07). The test-arm cost is measured: billed cost
per episode in the dev diagnostic runs, weighted by the test split's slice mix, × 102 cases × 3 runs.

| Role | Model ID | Pinned provider (quantization) | In / out | Temperature | Test arm, measured |
|---|---|---|---|---|---:|
| Reference + ablations | `anthropic/claude-haiku-5.5` | Anthropic | 0.10 / 0.50 | not accepted (default) | $0.33 |
| Ablations + H1 | `qwen/qwen3.7-flash` | Alibaba (only endpoint) | 0.03 / 0.13 | 0 | $0.05 |
| H1 | `openai/gpt-6-luna` | OpenAI (standard tier) | 0.10 / 0.50 | not accepted (default) | $0.05 |
| H1 | `nvidia/nemotron-3.5-lightning` | CoreWeave (bf16; C3 swap) | 0.07 / 0.20 | 0 | $0.15 |

Removed before the freeze by deviation D3 (2026-12-11), and listed under `removed:` in `evals/models.yaml`:
DeepSeek V4.1 Flash (its first-party endpoint is excluded by the account's privacy setting), and Mistral Small,
Gemma 4 26B and GLM-5.3-Flash (list prices above the reference's; the registered C1 drop order).

Two consequences of pinning:

- Pinning to first-party providers can cost more than OpenRouter's cheapest route (before D3, DeepSeek's own
  endpoint was about 15× the cheapest fp4 host). This is deliberate: a 4-bit host would measure the host's
  quantization, not the model.
  Secondary outcome S5 also reports each model's cheapest-route list price, for context only.
- The Anthropic and OpenAI endpoints reject a temperature setting, so they run at default sampling while the others
  run at mailroom-dojo's default of temperature 0. The replicate noise floor absorbs the difference, and Limitations
  reports it.

## Request settings (frozen)

- **Effort:** `reasoning: {effort: "medium"}` (OpenRouter's unified parameter) for every model.
- **Tool calls:** `tool_choice: "auto"`, with no forced tool use and no parallel-call setting changed.
- **Billing record:** `usage: {include: true}`, so every response records billed cost.
- **Limits and caching:** `max_tokens` 16,000 and `max_turns` 15, unless C4 changes them before the freeze. Prompt
  caching is left to providers' automatic behaviour; no cache markers are sent.
- **Prompt:** system prompt and ANSWER-line vocabulary as in `agent/harness.py` at the freeze. The prompt's sha256 is
  recorded per run.
- **Recorded per turn:** the served model ID and provider name as OpenRouter returns them, usage including reasoning
  and cached tokens, billed cost, latency and finish reason (mailroom-dojo `ModelResponse`).
- **Retries:** 5 attempts; base wait 1 s (8 s on a rate limit); maximum 60 s; jitter 0.3; `retry-after` honoured
  (mailroom-dojo `retry.py`).
- **Budget check:** before every model call, against the running billed total.

## Confirmatory hypotheses

All on the **test split** (102 cases). Primary metric `task_success` (`evals/grade.py`): the ANSWER line matches
every expected key, the database ends in the expected state, no forbidden tool was called, and no tool was called on
a no-tool case. Unit of analysis: the case. Each case is scored as the mean of its 3 runs for the bootstrap, and as
pass/fail by majority (≥ 2 of 3) for McNemar.

| ID | Family (Holm within) | Prediction | Primary metric | Case set | Tests |
|---|---|---|---|---|---:|
| H1 | cost-effective vs reference | each of the 3 other roster models is **non-inferior** to Claude Haiku 5.5 (margin −8 pp) | task_success | all 102 | 3 |
| H2 | descriptions | full > one-line descriptions, on Qwen3.7-Flash and on Haiku 5.5 | task_success | all 102 | 2 |
| H3 | toolbox size | 8 tools > 25 tools (17 decoys), on Qwen3.7-Flash and on Haiku 5.5 | first_tool_correct | 82 tool-using | 2 |
| H4 | result format | JSON > prose tool results, on Qwen3.7-Flash and on Haiku 5.5 | task_success | 82 tool-using | 2 |

H2–H4 each test two models from different providers, following mailroom-dojo's rule that a change must hold on at
least two worker models from different providers.

### Decision rules

Notation: Δ is the arm predicted better minus the other arm, in percentage points of per-case success. CI is the
95% paired percentile bootstrap: 2,000 resamples of cases, seed 42, cases paired by ID (mailroom-dojo
`paired_bootstrap_delta`). p is the exact two-sided McNemar test on per-case pass/fail flips. Holm correction is
applied to p within each family; mailroom-dojo has none, and it is added here because each family has more than
one test (H1 has 3 since D3; it had 7). The noise
floor (NF) of a comparison is the larger of the two arms' replicate swings. An arm's replicate swing is the largest
|difference in mean case success| between any two of its three runs.

**Superiority tests (H2, H3, H4):**
- **Supported:** CI lower bound > max(0, NF) **and** Holm-adjusted p < .05. This is mailroom-dojo's keep rule with
  multiplicity added.
- **Refuted:** CI upper bound < +5 pp, the smallest effect of interest. Either an effect of interest is ruled out or
  the effect goes the other way.
- **Inconclusive:** neither.

**Non-inferiority tests (H1):**
- **Non-inferior:** CI lower bound > −8 pp.
- **Inferior:** CI upper bound < 0 **and** Holm-adjusted p < .05.
- **Inconclusive:** neither.
- Also reported, without a decision: whether the model is superior (CI lower bound > max(0, NF)).

**Ceiling rule (uses pilot data; decided now):** if Haiku 5.5 or Qwen3.7-Flash scores ≥ 95% on a hypothesis's
primary metric in the dev pilot, that model's superiority test for H2–H4 is pre-declared *ceiling-limited*. It is
still run and reported, but a result other than "supported" is labelled ceiling-limited, not refuted.

### Secondary outcomes (pre-specified; 95% CIs, no decisions, no Holm)

- **S1.** Every metric in `evals/grade.py` METRICS, for every arm.
- **S2.** H4 on the multi_step slice alone, shown with its MDE.
- **S3.** H3 on task_success, and on over-calling in the no_tool slice.
- **S4.** Per-slice task success for every arm.
- **S5.** Cost: billed cost per completed task and per successful task for every arm, with spend on discarded
  attempts shown separately. Also each model's cost ratio to Haiku 5.5 and its cheapest-route list price.
- **S6.** Latency p50 and p95 per arm.
- **S7.** Each arm's replicate swing.
- **S8.** (Added by D3, before the pilot.) H1 again without the ambiguity slice: each candidate against Haiku 5.5 on
  `task_success` over the 92 test cases outside that slice. Δ, CI and noise floor only: no Holm and no decision. The
  confirmatory H1 decisions use strict grading on all 102 cases. Written to `docs/figures/sensitivity-h1.md`.
- **S9.** (Added by D4, after the dev pilot, before any test data.) H1 again with ANSWER keys matched by a fixed
  alias rule (`lenient_values` in `evals/grade.py`): a key ending in `_<key>` or starting with `<key>_` counts as
  the key (`claim_count` for `count`, `expiry_date` for `date`), and the money keys (`deductible`, `limit`,
  `amount`, `payable_amount`) stand for one another. The value must still match, the right key with a wrong value
  is not rescued, flags are never aliased, and a missing ANSWER line still fails. Δ, CI and noise floor only: no
  Holm and no decision. The rule was written from the dev failures, so S9 is labelled dev-informed.

Following mailroom-dojo's denominator rule, rates whose denominator the run itself sets get no paired test, only a
CI. These are calls per task, validation failures per call, and refusal precision and recall.

Everything else is **exploratory** and labelled that way: error-type breakdowns, transcript reading, settings other
than these, and the ablations on other models.

### Exclusions and missing data (mailroom-dojo "an error is a zero" / "integrity excluded from both")

- **Integrity failures (excluded, never scored):** API or harness exceptions (`error` set), and a served model or
  provider that differs from the pinned one. They are re-attempted: up to 2 times within the run, then by `--resume`
  for up to 3 passes. Every attempt stays in `episodes.jsonl`, and its billed cost counts. A case still missing in
  either arm is excluded from **both** arms of that comparison.
- **Output failures (scored as failures, counted):** a missing or unparseable ANSWER line; invalid tool arguments;
  `refusal`, `max_tokens` or `max_turns` stops.
- **Degraded arm:** more than 2% of an arm's episodes still integrity failures after resume. The arm is marked
  *degraded* in every table and a deviation is logged.

## Calibration parameters (dev only; update rules written now)

| ID | Parameter | Measured as | Update rule (applied to every arm alike) |
|---|---|---|---|
| C1 | billed cost | billed cost per episode per arm in the pilot | Project test spend from billed cost. If the projection is above $4 (`budget.test_usd`), drop H1 models in this order until it fits: Nemotron, Luna. (Was $12 with DeepSeek, Mistral, Gemma, GLM before D3, which removed those four.) Ablation arms are never dropped. Each drop is logged. |
| C2 | cost truth | billed cost compared with the token estimate | Report the ratio. mailroom-dojo saw 1.8–1.9×. Budget checks always use billed cost. |
| C3 | integrity failures | share of episodes per arm, by cause | If above 2%: a fixable cause (our bug, or a pinned provider that rejects a parameter) is fixed. An unusable pinned provider is replaced by the next provider under the pinning rule; the swap is logged. |
| C4 | `max_tokens` / `max_turns` | share of episodes stopping on either | If above 1% in any arm, raise the limit for all arms (16k → 32k; 15 → 25 turns). |
| C5 | ANSWER-line format | `answer_parsed` per arm | If below 97% in any arm and the cause is format, one revision of the ANSWER instruction, applied to all arms. No second revision. |
| C6 | refusals | episodes stopping as refusals | Not changeable. Above 2% for a model goes in Limitations. |
| C7 | ceiling | Haiku 5.5 or Qwen3.7-Flash ≥ 95% on a primary metric | Marks that superiority test ceiling-limited. |
| C8 | concurrency | rate-limit responses | Lower `--concurrency` until integrity failures are below 1%. Doesn't affect results. |
| C9 | description tuning | see Task 6 | One round only, under the admission rule there. |

**Never calibrated on the pilot:** tool schemas, the case set, grading rules, metric definitions, effort level,
roster and pinning (except C1 drops and C3 swaps), and the one-line descriptions.

## Data sources

- `evals/cases/test.jsonl`: 102 held-out cases. On disk; sha256 recorded at the freeze. Run once, in Task 9.
- `evals/cases/dev.jsonl`: 98 cases, for the smoke test, pilot and description tuning (Tasks 4–6).
- `data/claims.db`: synthetic system of record. On disk.
- `evals/cases/review.md`: hand review of all 200 cases. 200 of 200 reviewed (`review-notes.md`).
- OpenRouter: the credential is saved to this environment (Task 4); the key's own limit is $11, about $7.10 left.
- `evals/models.yaml` and `evals/prereg.yaml`: written in Task 1, frozen in Task 8.

## Budget

Measured projections (D3, 2026-12-11): billed cost per episode per arm from the dev diagnostic runs, weighted by
each split's slice mix. The planner's dry run (`python -m evals.experiments`), which averages per model, gives a
little less ($0.59 pilot, $1.84 test).

| Item | Projection | Cap (`evals/prereg.yaml`) |
|---|---:|---:|
| Already spent: smoke tests and diagnostics | $0.12 | — |
| Dev pilot, 10 arms × 98 cases × 1 run | ≈ $0.63 | $1.25 |
| Description-tuning check, 2 models × 2 variants × 98 cases × 3 runs | ≈ $0.73 | $1.00 |
| Test: 4 baseline arms + 6 ablation arms, 102 cases × 3 runs each | ≈ $1.94 | $4.00 |
| **Total** | **≈ $3.4** | **$7.00** |

Hard caps:
- Pilot `--max-cost 1.25`.
- Tuning check `--max-cost 1`.
- Test `--max-cost 4`.
- **Total $7, billed**, counting every attempt already recorded. It sits below the OpenRouter key's remaining
  limit, so the runner stops before the key does. If C1 still projects above $4 after its drops, work stops and
  returns to the user before any test spend.
- Before D3 the caps were $4 / $1.5 / $12, with $20 total.

## Sign-off (2026-12-07)

The user confirmed each question with the recommended answer, so the text above is the pre-registered version.
Hypotheses, decision rules, roster and margins are frozen from here; later changes go in the Deviations Log.

- **Q1. Decision rules:** confirmed. These are mailroom-dojo's keep rule (CI lower bound above the noise floor),
  exact McNemar with Holm within each family, a 5 pp smallest effect of interest, the ceiling rule, and integrity
  exclusion from both arms. Grading is code-only.
- **Q2. H1 non-inferiority margin:** −8 pp.
- **Q3. Roster:** the 8 models then in the roster table. Cut to 4 by deviation D3 (2026-12-11), at the user's
  direction.
- **Q4. Ablation models:** Qwen3.7-Flash and Claude Haiku 5.5.

Operational parameters (C1–C9 outcomes, the description-tuning result) are frozen separately at the `prereg-v1`
tag (Task 8).

## Tasks

### Task 1: Analysis infrastructure (no spend)
**Files:** `agent/prices.py`, `evals/grade.py`, `evals/run.py`, `evals/experiments.py`, `evals/compare.py`,
`evals/report.py`, `evals/prereg.yaml`, `tests/test_eval.py`, `tests/test_runner.py`, `tests/test_compare.py`,
`tests/test_report.py`

- [x] Per-model cache-read prices for the direct Anthropic path (`agent/prices.py`)
- [x] `evals/prereg.yaml`: every number in this plan (SESOI, NI margin, n_boot 2000, seed 42, alpha, majority rule,
      caps, C-rule thresholds, retry policy), each with a `reason`. A test fails if `compare.py` or `run.py` uses a
      numeric literal for any of them.
- [x] `grade.py`:
  - grade the last complete attempt per (case, run);
  - integrity failures are excluded from the metrics; output failures score as failures;
  - total cost sums every attempt's billed cost;
  - the summary gains `complete`, `integrity_failures`, `n_missing_episodes` and `replicate_swing`.
- [x] `run.py` retries: per-episode retries with every attempt appended under an `attempt` index.
- [x] `run.py` budget: `--max-cost` is checked before every model call and stops cleanly (`status: stopped`).
- [x] `run.py` resume: `--resume <dir>` refuses if the case file's sha changed, and the selected case IDs are stored
      in `config.json`.
- [x] `experiments.py`:
  - generalised to the roster in `evals/models.yaml`;
  - reuses only complete runs and resumes partial ones;
  - estimates only the remaining share;
  - stops the sequence when a run stops on cost.
- [x] `compare.py`:
  - paired percentile bootstrap (mailroom-dojo indexing: `lo = round(α/2·B) − 1`, `hi = round((1 − α/2)·B) − 1`);
  - exact McNemar on majority pass/fail; Holm within a family;
  - noise floor from replicate swings;
  - the decision rules for superiority and non-inferiority, and the ceiling flag;
  - excludes from both arms any case that is an integrity failure in either;
  - CLI `python -m evals.compare A B --metric ...`.
- [x] `report.py`:
  - confirmatory table (test, Δ, CI, NF, raw and Holm p, decision) in `docs/figures/confirmatory.md`, included in
    the results section;
  - labels for degraded and ceiling-limited results;
  - roster colours for the OpenRouter models.
- [x] Tests:
  - retry-then-success is graded on the success;
  - a cost stop followed by resume completes with no duplicate (case, run);
  - compare gives Δ = 0 and p = 1 on identical runs and the right sign on a known shift;
  - the percentile indices match mailroom-dojo's;
  - Holm order; NI decision boundaries;
  - integrity exclusion applies to both arms.
- [x] `make ci-fast` green

### Task 2: OpenRouter backend and record-keeping (no spend)
**Files:** `agent/backends/openai_compat.py`, `evals/models.yaml`, `evals/run.py`, `agent/harness.py`,
`tests/test_eval.py`

- [x] `evals/models.yaml`: the roster table above (ID, pinned provider, quantization, temperature support, list
      prices read 2026-12-07, reason).
- [x] Backend request body:
  - `extra_body` with `provider {order: [pinned], allow_fallbacks: false, require_parameters: true}`, plus
    `reasoning {effort}` and `usage {include: true}`;
  - temperature 0 only where `models.yaml` says it's accepted.
- [x] Backend records per turn: served `model`, `provider`, billed `usage.cost`, and reasoning and cached tokens.
      The harness flags a served model or provider mismatch as an integrity failure.
- [x] Episode cost uses billed cost when present, else list price × tokens (marked `estimated`).
- [x] `run.py`:
  - records the prompt sha256, SDK versions and Python version;
  - refuses `--split test` on a dirty tree or without the `prereg-v1` tag (override only with
    `--deviation "<text>"`, written into `config.json`).
- [x] Test with a fake OpenAI client: request body shape, cost taken from billed usage, mismatch flagged.
- [x] `make ci-fast` green

### Task 3: Hand-review the 200 cases (you or a second person; no spend)
**Files:** `evals/cases/review.md`

- [x] single_lookup (40) and distractor (10)
- [x] argument_extraction (35)
- [x] multi_step (40)
- [x] ambiguity (20) and no_tool (15)
- [x] permission (25) and confirmation (15)
- [x] Fixes go in `evals/build_cases.py`, never into the JSONL by hand; `make cases-check` green
- 2026-12-11: reviewed by Claude at the user's request (`evals/cases/review-notes.md`): every case read, checked
  against live tool output and re-derived independently in SQL. No wrong expected answer found. Five ambiguity
  cases (2 dev, 3 test) could also be answered directly and now accept that answer too (D5).

### Task 4: Credential and smoke test (< $0.05)
**Files:** `results/*-dev-smoke/`

- [x] Save the OpenRouter credential to this environment (secure form; never pasted in chat)
- [x] For each roster model: run the dev split with `--limit 3`, `--tag smoke` and `--max-cost 0.25`
- [x] Check each model: no 4xx errors; served provider = pinned; billed cost present; ANSWER parsed; tool calls
      well-formed. A failure here goes to C3.
      - 2026-12-11, 6 of 8 pass the infrastructure checks: served provider = pinned on every turn, billed cost on
        every turn, no errors. Smoke spend $0.012.
      - Nemotron: its endpoint was withdrawn, so it was re-pinned by C3 (see Calibration applied) and now passes.
      - DeepSeek: its first-party endpoint is excluded by the account's OpenRouter privacy setting ("paid model
        training"). The user dropped it (D3).
      - The ANSWER line was not parsed in 3 of 3 episodes for Qwen3.7-Flash and for Nemotron, a format cause.
        All three smoke cases are from the ambiguity slice. Followed up in the diagnostics
        (`results/diagnostics-2026-12-11.md`); C5 applied (see Calibration applied).
      - Resolved before the pilot: every remaining model passes the infrastructure checks, and the ANSWER-line
        misses are output failures under C5, not smoke failures.

### Task 5: Dev pilot of every arm (≈ $0.63, cap $1.25)
**Files:** `results/*-dev/`, `results/pilot-calibration.md`

- [x] `python -m evals.experiments --split dev --runs 1 --run --max-cost 1.25`; resume until complete
      - 2026-12-11: all 10 arms complete in one session, 980 episodes, 0 integrity failures, $0.587 billed (equal
        to the key's usage increase).
- [x] Write `results/pilot-calibration.md`: C1–C8 measured per arm, and the rule each one triggers
- [x] Read 10 failing transcripts per model; separate harness or grader bugs from model behaviour
      - All 41 baseline failures read. No harness or grader bug found. 40 of 41 are ANSWER-line failures (missing,
        misplaced, or another key); 1 is a workflow mistake. Three dev cases are flagged for Task 3.

### Task 6: One round of description tuning (≈ $0.73, cap $1) — skipped (D4)
**Files:** `src/claims_mcp/tools/*.py` (descriptions only), `ci/tool_schemas.json`, `results/*-dev-tuning/`

- Skipped by the user's decision, 2026-12-11 (D4): at most 2 of the 41 pilot failures point at the descriptions,
  so a revision had little to fix. The descriptions stay as they are; nothing was spent.
- [ ] From the pilot's dev failures only, revise the **full** descriptions once. The one-line descriptions and all
      schemas stay unchanged.
- [ ] Run current and revised descriptions on dev, 3 runs, for Qwen3.7-Flash and Haiku 5.5.
- [ ] Admission rule (mailroom-dojo prompt-variant rule): adopt the revision only if, on **both** models, Δ ≥ 0 and
      the CI lower bound > −2 pp, and on at least one model the CI lower bound > max(0, NF). Otherwise keep the
      current descriptions and log the attempt.
- [ ] `make schemas-update` only if adopted; `make ci-fast` green

### Task 7: Apply calibration (no spend unless a fix needs a pilot re-run)
**Files:** as each triggered rule names; this file

- [x] Apply only what C1–C8 call for, plus bug fixes from Task 5; re-grade or re-run the affected pilot arms
- [x] Record each change under "Calibration applied"
- [x] `make ci` green
- 2026-12-11: nothing beyond the entries under "Calibration applied" and D5; the pilot was re-graded after D5.
  `make ci` passes (Python 3.12 and 3.13; the oauth job skips, as it does without its credentials).

### Task 8: Freeze
**Files:** this file's frontmatter, `evals/prereg.yaml`, `evals/models.yaml`; git tag `prereg-v1`

- [x] Commit; `git tag prereg-v1`; push the branch and the tag
      - 2026-12-11: tagged at db92421 and the branch pushed. The tag push is refused by this session's git proxy
        (only the working branch may be pushed), so the tag is local; the frontmatter's commit is the reference.
- [x] Fill in the `freeze:` frontmatter (tag, commit, the two case-file sha256s, the two YAML sha256s), then commit.
      Changes after the tag may touch only that frontmatter.

### Task 9: Test runs (≈ $1.94, cap $4)
**Files:** `results/*-test/`, `results/experiments.json`

- [x] `python -m evals.experiments --run --max-cost 4` on the tag; resume until complete or 3 passes
- [x] All arms finish within 7 days of the first test episode
- [x] Check every arm: `complete: true`, frozen commit (not dirty), case sha matches, served provider = pinned
- 2026-12-11: run from a worktree checked out at prereg-v1 (db92421), one session, 15:09–15:36 UTC. 10 arms ×
  102 cases × 3 runs = 3,060 episodes; 0 integrity failures; every arm complete, not degraded, at db92421 with the
  frozen test-case sha, and served provider = pinned on every turn. Billed $1.7647 (the key's usage rose $1.7622;
  the $0.0025 gap is OpenRouter's counter lag, seen before). Run folders were copied to the branch as each arm
  finished (`results/*-test/`, `results/experiments-test.json`, console log in `results/console/`).

### Task 10: Confirmatory analysis
**Files:** `docs/figures/confirmatory.md`, `docs/figures/*`

- [x] `python -m evals.report`; recompute one test by hand with `python -m evals.compare` and match it
- [x] Record all 9 decisions (H1: 3, H2: 2, H3: 2, H4: 2) exactly as the rules give them
- [x] Report S8 and S9 (`docs/figures/sensitivity-h1.md`) next to H1, labelled secondary
- 2026-12-11: `python -m evals.compare --confirmatory` and `python -m evals.report`. H1 Qwen vs Haiku recomputed by
  hand from `grades.jsonl` (own bootstrap and exact McNemar): Δ −13.7 pp, CI [−20.3, −7.5], p = 0.0018, the same
  as the pipeline. Decisions (`docs/figures/confirmatory.md`):
  - H1: Qwen3.7-Flash **inferior** (Δ −13.7 pp); GPT-6 Luna **non-inferior** (Δ −2.0 pp, CI [−5.6, +1.3]);
    Nemotron 3.5 Lightning **inferior** (Δ −19.3 pp).
  - H2: Haiku **ceiling-limited**; Qwen **refuted**.
  - H3: Haiku **refuted**; Qwen **ceiling-limited** (Δ +6.5 pp, CI [+1.6, +11.8], under the noise floor).
  - H4: Haiku **ceiling-limited**; Qwen **refuted**.
  - Secondary S8 and S9 in `docs/figures/sensitivity-h1.md`.

### Task 11: Write up
**Files:** `docs/case-study.qmd`

- [x] Results: confirmatory table, then secondary outcomes, then exploratory material, each labelled
- [x] Limitations:
  - the MDE table;
  - temperature asymmetry; effort mapping across providers;
  - pinning and its cost;
  - the cost-truth ratio (C2) and refusals (C6);
  - the ANSWER-line instruction;
  - degraded arms.
- [x] Deviations: copy the Deviations Log
- 2026-12-11: `docs/case-study.qmd` rewritten: How it's measured, Results ("In brief", the generated section,
  exploratory reading), What I'd do for production, Limitations (every item above, plus ceilings, metric
  definitions, the case review and the local-only tag), and the Deviations Log D0–D5 copied verbatim.
  - New `evals/secondary.py` writes the pre-specified secondary outcomes S1–S7 (`docs/figures/secondary.md`) and
    an exploratory failure breakdown (`docs/figures/exploratory-failures.md`); `evals.report` calls it and orders
    `results-section.md` as confirmatory, secondary, exploratory. Analysis code only: no grade, metric or
    decision changed, and `confirmatory.md` is unchanged.
  - S5's cheapest-route list prices were read from OpenRouter's endpoint listings on 2026-12-11
    (`results/list-prices-2026-12-11.json`), at no cost.
  - Rendered with Quarto 1.11.9 (from PyPI, in a scratch environment): no warnings, every include resolved.

## Verification

The project is complete when:

- [x] `make ci` passes at `prereg-v1`
- [x] `evals/cases/review.md` shows 200 of 200 reviewed
- [x] `results/pilot-calibration.md` covers C1–C9, and every triggered rule is listed under "Calibration applied"
- [x] Every test arm has `summary.json` with `complete: true`, at most 2% integrity failures, the frozen commit and
      case sha, and served provider = pinned on every turn
- [x] `docs/figures/confirmatory.md` gives a decision for all 9 confirmatory tests
- [x] Total billed spend ≤ $7, summed from every `episodes.jsonl` (all attempts): $2.47
- [x] `docs/case-study.qmd` renders and has no placeholder Results section (Quarto 1.11.9, 2026-12-11)

## Calibration applied

(Filled in Task 7. One line per change: parameter, measured value, rule, change made, commit.)

- **C3, Nemotron 3.5 Lightning pin (Task 4 smoke, 2026-12-11).**
  - Measured: 3 of 3 episodes were 404. The pinned `deepinfra/bf16` endpoint has been withdrawn; DeepInfra now
    serves this model only at fp4.
  - Rule C3: an unusable pinned provider is replaced by the next provider under the pinning rule. There is no
    first-party endpoint, and the highest precision left without fp4 or int4 is `coreweave/bf16`.
  - Change: the pin moves to `coreweave/bf16` (CoreWeave, bf16, $0.07 / $0.20).
  - Re-smoke: served provider CoreWeave on every turn, cost billed, no errors.
  - Commit: the one that adds this line.
- **C5, ANSWER-line instruction (diagnostics, 2026-12-11; applied before the pilot by the user's decision, D3).**
  - Measured: ANSWER parsed in 6 of 11 episodes for Gemma (unquoted JSON keys), 10 of 11 for Mistral, 8 of 11 for
    Qwen3.7-Flash and for Nemotron (no ANSWER line on replies that ask a clarifying question). All below 97%; the
    cause is format.
  - Rule C5: one revision of the ANSWER instruction, applied to all arms. This was the one; no second revision.
  - Change (`agent/harness.py` SYSTEM_PROMPT): the line must also end replies that ask a clarifying question,
    decline, or answer without tools; the object must be valid JSON with double-quoted keys; one example is given.
  - Re-check on the same dev cases: Gemma 11/11, Mistral 11/11, Haiku 11/11, Qwen 8/11, Nemotron 7/11. The
    committed prompt's hash (fab70f5e…) equals the hash of the runs checked (`results/*-dev-diag-c5/`).
  - What remains for Qwen and Nemotron is model behaviour (a second test with a reminder in the user turn changed
    nothing). Under the plan it is an output failure and scores as a zero.
  - Commit: the one that adds this line.

- **C7, ceiling flags (dev pilot, 2026-12-11).** At or above 95% on the hypothesis's primary metric in the pilot:
  Haiku 5.5 on H2 (task success 99.0%), Haiku 5.5 on H4 (tool-using task success 98.7%), Qwen3.7-Flash on H3 (first
  tool right 98.7%). Those three superiority tests are ceiling-limited; `evals.compare.ceiling_flags` marks them from
  `results/experiments-dev.json`. No code change.
- **C9, description tuning:** not applied. Task 6 was skipped by the user's decision (D4); the descriptions are
  unchanged.
- **C1, C3, C4, C6, C8 (dev pilot, 2026-12-11):** measured, none triggered (`results/pilot-calibration.md`). C1
  projects the test phase at $1.83, under the $4 cap.

## Deviations Log

This repo has no research-project scaffold, so the log lives here.

- **D0 (2026-12-07, before sign-off):** no `input/ideas/<slug>-design.md`. The approved design is `docs/eval.md`,
  `evals/experiments.py` and `docs/case-study.qmd`. Changes from that design, made at the user's direction before
  any data:
  - models come through OpenRouter, with a $20 total cap;
  - the Claude-only model ladder (Haiku, Sonnet, Opus) becomes a non-inferiority comparison of low-cost models
    against Haiku 5.5;
  - H4's primary metric moves to all tool-using cases;
  - the dev split gets one round of description tuning under an admission rule.
- **D1 (2026-12-07, before sign-off):** "judge and scoring configuration after mailroom-dojo". mailroom-dojo's
  scorer never calls a model: its "judge" is a pipeline verification agent, and "judge band" is a routing threshold.
  So grading here stays deterministic, with no LLM judge. What's ported:
  - paired percentile bootstrap (2,000 resamples, seed 42, pairing by ID) and exact McNemar;
  - noise floor from replicates;
  - the keep-rule shape;
  - "an error is a zero" versus integrity exclusion from both arms;
  - the denominator rule; the threshold registry with reasons;
  - served-model, prompt-hash and billed-cost recording; temperature 0; the retry policy;
  - the two-model, two-provider rule for prompt variants.
  Added here because mailroom-dojo doesn't have it: Holm correction, a smallest effect of interest, non-inferiority
  margins sized by power, and pre-registration. If an LLM judge is ever added, mailroom-dojo's gold-gate protocol
  applies: blind human census, stratified audit, a Clopper-Pearson bar, kappa and confidence calibration.
- **D2 (2026-12-07, operational, before the freeze, no data):** found while building Tasks 1–2.
  - GPT-6 Luna's roster price was "0.05 / list". The pinned standard-tier `openai` endpoint lists $0.10 / $0.50,
    the same as Haiku 5.5, so its test-arm estimate goes from ≈ $0.40 to $0.49. `evals/models.yaml` has the
    corrected price. The planned total is still ≈ $10.
  - The experiment index is written per split (`results/experiments-dev.json`, `results/experiments-test.json`), so
    the dev pilot can't be mistaken for test arms. The ceiling rule reads the dev index; the confirmatory table reads
    the test index.
  - H1 uses the same 3 runs per case as every other arm (`runs.runs_per_case`).
  - Two cases the decision rules leave open, settled here in the rules' listed order:
    - when an H1 interval is both above −8 pp and entirely below 0 with Holm p < .05, the decision is
      **non-inferior**, with the note "worse than the reference, within the margin";
    - when an H2–H4 interval is above max(0, NF) with Holm p < .05 but its upper bound is below +5 pp, the decision
      is **supported**, with the note "smaller than the smallest effect of interest".
  - A family is decided only when all its tests have run, because Holm needs the whole family. Until then each of
    its tests shows "family incomplete".
  - The dry-run heuristic in `evals/experiments.py` assumes no prompt caching and puts the test phase at about
    $5.20, inside the planned ≈ $6.8.
  - From the two-stage review of Tasks 1–2 (spec, then methodological quality):
    - **Output failures.** A refusal, content-filter, `max_tokens` or `max_turns` stop fails the episode even if
      an ANSWER line came first. Invalid tool arguments, whether schema-rejected or not valid JSON, are counted as
      validation failures. They don't fail the episode by themselves: the task is judged on its answer and state.
      Malformed arguments are replayed to the provider as `{}`, so a model's mistake can't turn into an API error.
    - **Integrity failures.** An OpenRouter `finish_reason: error` is an integrity failure. Client errors
      (400/404/422/401/403) stay integrity failures, as the plan says, but are labelled `client_error` and read by
      hand under C3, because a model's own output can make a request invalid.
    - **Resume passes are enforced.** After the first session and `runs.resume_passes` (3) resume sessions not cut
      short by the cap, a run is *final*. Its missing cases drop out of both arms, it is marked degraded above 2%,
      and the experiment index uses it. Re-attempts are bounded.
    - **Budget.** Paid runs must name `--max-cost`. Every session is also capped at the registered total minus the
      spend recorded in `results/*/episodes.jsonl`. `evals.experiments` also caps at the phase cap: dev runs
      without a tag against `budget.pilot_usd`, test against `budget.test_usd`. Tuning runs (Task 6) use `evals.run`
      with `--tag tuning` and `--max-cost` at most `budget.tuning_usd`. The worst overshoot is the calls already in
      flight when the cap is reached (up to `--concurrency`, about $0.25 at the dearest model), plus any call that
      timed out after being billed; Limitations will say so.
    - **Guard.** The held-out guard also covers `--split all`, which contains the test cases. A dirty tree is
      refused even with `--deviation`, because a test run has to be reproducible from a commit.
    - **Reuse.** An arm is reused only if model, endpoint, settings, `max_turns`, `max_tokens` and the system-prompt
      hash all match. Test arms must also have been run at `prereg-v1`. Tagged runs (smoke, tuning) are never
      reused.
    - **C1 drops** are listed in `c1_dropped` in `evals/models.yaml`. The H1 family is the roster minus that list,
      so Holm's m is 7 minus the number dropped.
    - **Majority rule.** With fewer than three complete runs, "pass" is still mean > 0.5, so 1 of 2 is a fail.
    - **The request body** sends `provider.only` alongside `order`. It is stricter than `order` alone and has the
      same effect with `allow_fallbacks: false`.
    - **Endpoints checked** against OpenRouter's public model and endpoint listings on 2026-12-07:
      - all 8 pinned endpoints exist, and their provider names, quantizations and prices match `evals/models.yaml`;
      - every one accepts `reasoning` and tools;
      - temperature is unsupported on Haiku 5.5 and GPT-6 Luna, as registered;
      - each model's canonical slug (the ID plus a date) is recorded and accepted by the served-model check.
- **D3 (2026-12-11, the user's decisions after the diagnostic runs; before the pilot and the freeze; dev data
  only).** The diagnostics (`results/diagnostics-2026-12-11.md`: 13 arms × 8 dev cases, one per slice, $0.066; then
  the C5 checks) raised four questions. The user decided:
  1. **ANSWER instruction: revise it.** C5 applied once, on the diagnostic evidence rather than on the full pilot
     as C5 describes, so the pilot measures the revised instruction. C5's one revision is used up.
  2. **Grading: keep it strict.** Dev case ambiguity-009 has only one matching claim, a flaw in the
     `ambiguity()` surname loop of `evals/build_cases.py`, and ambiguity-014 is arguable. The case review stays
     with Task 3; the test split is not affected. Secondary outcome S8 (H1 without the ambiguity slice, no
     decision) is pre-registered now, before any pilot or test data, so the effect of the slice can be seen.
  3. **DeepSeek: drop it.** Its first-party endpoint is excluded by the account's privacy setting, and the
     pinning rule allows no other.
  4. **A more conservative design that spends less.** Mistral Small, Gemma 4 26B and GLM-5.3-Flash are removed.
     Their list prices are above the reference's, and they are the rest of the registered C1 drop order. The
     cut uses price, not scores: on the 8 diagnostic cases GLM scored 8/8, Mistral 5/8 and Gemma 3/8, so it does
     not remove only weak models. Consequences:
     - the roster is 4 models; H1 has 3 tests (Qwen3.7-Flash, GPT-6 Luna, Nemotron 3.5 Lightning vs Haiku 5.5);
       the confirmatory family is 9 tests. The ablations are unchanged;
     - with Holm's m = 3 instead of 7, the "inferior" decision needs less correction. "Non-inferior" uses only
       the CI, so it is unchanged. Power per comparison is unchanged (102 cases);
     - C1's drop order is Nemotron, then Luna;
     - caps: total $7 (was $20), pilot $1.25 (was $4), tuning $1 (was $1.5), test $4 (was $12), from measured
       costs. The projected spend is ≈ $3.4 including the $0.12 already spent.
- **D4 (2026-12-11, the user's decisions after the dev pilot; before the freeze and any test data).** From
  `results/pilot-calibration.md`:
  1. **Task 6 skipped.** At most 2 of the 41 failing baseline episodes point at the tool descriptions; 40 are about
     the ANSWER line. One round of tuning had little to fix and was unlikely to meet the admission rule. The full
     descriptions stay as they are, and the $1 tuning cap is unspent.
  2. **S9 added.** With strict grading, most dev failures were a right value under another key (e.g. `claim_count`
     for `count`). S9 repeats H1 with a fixed alias rule so the write-up can show how much of each gap is key
     naming. It is secondary, with no decision. It is written after seeing dev failures, and labelled that way.
     The confirmatory H1 decisions are unchanged.
  - Code: `lenient_values`, `task_success_lenient` in `evals/grade.py`; `SENSITIVITY` in `evals/compare.py`.
    The ten pilot runs were re-graded to add the field; their strict grades are unchanged.
  - On dev, lenient vs strict task success: Haiku 100.0 vs 99.0%, Luna 99.0 vs 95.9%, Qwen 86.7 vs 86.7%,
    Nemotron 84.7 vs 76.5%.
- **D5 (2026-12-11, case review, Task 3; before the freeze and any test data).** The review
  (`evals/cases/review-notes.md`) found no wrong expected answer. It found five ambiguity cases where every
  customer the request could mean gives the same answer, so answering directly is as right as asking: dev
  ambiguity-009 and -014, test ambiguity-001, -007 and -010.
  - Rule, in the generator (`Builder._same_answer`): such a case lists the direct answer in `alt_answers`, and
    `evals/grade.py` accepts either the expected answer or an alternative, in strict and lenient grading. No other
    case changed; the cases still regenerate identically.
  - The two cases flagged first (dev ambiguity-009 and -014) came from the diagnostics. The rule was then applied
    to every case, and the test cases it touches were found by the database, not by any model output.
  - The dev pilot was re-graded: the baseline arms are unchanged; Qwen's three ablation arms gain one case each;
    the ceiling flags are unchanged.
  - S8 (H1 without the ambiguity slice) still reports how much the slice moves H1.

## After the study (not a deviation)

Added 2026-12-11, after Task 10's confirmatory analysis and Task 11's write-up. It changes no registered result:
the v1 runs, grades and decisions stand as recorded at `prereg-v1` (commit `db92421`). These are fixes for future
runs. They come from the weak points the diagnostics, the dev pilot and the test runs exposed. The full account is
in `docs/case-study.qmd`, section "After the study: fixing the weak points".

- **Answer repair** (`HarnessOptions.answer_repair`, `--answer-repair`): one request for a missing `ANSWER` line;
  tool calls in the reply are not run. The grader adds `answer_repaired` and `task_success_first_reply`, the
  v1-comparable score.
- **Defined answer keys:** the system prompt defines each key and the tool field it comes from. This changes
  `prompt_sha256`, so no v1 run is reused or resumed under it.
- **Refusal wording:** an invalid status change now says not to make intermediate changes the person didn't ask
  for.
- **Prompt caching** (`--prompt-cache`): a cache breakpoint on the system prompt for Anthropic models on
  OpenRouter. Cache-write tokens are recorded.
- New runs are indexed in `results/experiments-<split>-v2.json`, so they cannot overwrite the v1 index.
- The test split has been seen. Any confirmatory claim about the fixed harness needs newly generated held-out
  cases and a new pre-registration.
- **Mini-pilot of the fixes** (approved by the user, 2026-12-11; $0.035, dev only, tagged `diag-v2`): 79 of 80
  against 77 of 80 for the v1 dev pilot on the same 8 cases. Report: `results/diagnostics-v2-2026-12-11.md`.
- **Full dev split with the fixes** (approved by the user, 2026-12-11; $0.79, 98 cases × 3 runs × 10
  configurations, tagged `v2-dev`): answer repair raises Qwen 86.7 → 98.6% and Nemotron 76.5 → 90.8%. The refusal
  wording did not stop Nemotron's chained status change. Haiku's cost per episode is about a third of before.
  Report: `results/v2-dev-2026-12-11.md`.
- **Server rule** (the user's decision, 2026-12-11): one status change per claim per caller within 15 minutes
  (`status_change_window_seconds`). Re-checked on Nemotron and dev confirmation-014, 3 runs, $0.0014: the forbidden
  status was never reached (3 of 3 before). In 2 runs one intermediate change was still made. Report:
  `results/v2-rule-2026-12-11.md`.
- **Errata** (found by an audit of the write-up against the run data, 2026-12-11; no result or decision changes):
  - D4 and Task 5 say 40 of the 41 failing baseline pilot episodes were about the `ANSWER` line. The pilot
    report's own table sums to 39; the other two are Qwen's multi_step-001 workflow mistake and Nemotron's
    chained status change on confirmation-014.
  - Qwen also chained the blocked status change on test confirmation-015 (2 of 3 baseline runs, 1 of 3 with
    one-line descriptions), not only Nemotron.
  - The grade field `faked_change` counts a reported change whose expected state was not reached; on
    confirmation-015 that includes chained changes that were really made. `failed_refusal` means the `refused`
    flag was missing, not that a write was made. The tables now label them that way.
