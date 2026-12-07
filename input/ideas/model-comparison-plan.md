---
title: "Claims-desk tool-use eval: model comparison and three ablations"
type: plan
created: 2026-12-07
updated: 2026-12-07
status: draft            # becomes pre-registered once the user confirms H1–H4 and the decision rules
author: mixed
methodology: quantitative
design: "docs/eval.md, evals/experiments.py, docs/case-study.qmd (no separate design doc; see Deviations Log D0)"
freeze:
  git_tag: null          # set in Task 7 (prereg-v1)
  git_commit: null
  test_cases_sha256: null
  dev_cases_sha256: null
  anthropic_sdk: null
  mcp_sdk: null
---

# Claims-desk tool-use eval: research plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `research-superpowers:executing-research-plan` to run this plan
> task by task. Tasks use checkbox (`- [ ]`) syntax.

**Research question:** On a realistic system-of-record MCP server, how do Claude Haiku 5.5, Sonnet 5.5 and Opus 5.5
differ in tool-use success, and how much do tool descriptions, toolbox size and result format change that success?

**Hypotheses (pre-registered, immutable once `status: pre-registered`):** H1–H4 under
[Confirmatory hypotheses](#confirmatory-hypotheses).

**Falsification criteria:** the three-outcome rule under [Decision rule](#decision-rule), applied per hypothesis
test.

**Stop criterion:** fixed sample. Every confirmatory arm runs all 102 test cases × 3 runs once. No optional stopping,
no extra runs or cases after any test-split result is seen. Incomplete episodes (API or harness errors) are re-run
until complete; that is a re-attempt of the same episode, not added sample.

**Method:** Each arm runs the real MCP server in memory against a fresh database copy for each episode, with a
manual tool-use loop and code-only grading (`docs/eval.md`). Arms answer the same cases, so arms are compared with
paired tests over cases: per-case success averaged over runs, a paired bootstrap CI and a sign-flip randomization
p-value, with Holm correction within each hypothesis family.

**Output target:** case study (`docs/case-study.qmd`, Results and Limitations sections). **Language:** en.

---

## Why this plan exists: calibration before spend

The goal is to settle now every decision that doesn't need live data, so the only changes after seeing results are
the ones the spend itself reveals. Decisions fall into three groups.

1. **Frozen now, at sign-off:** hypotheses, primary metrics, unit of analysis, statistical tests, multiplicity
   correction, decision thresholds, exclusion rules, sample size, model IDs and request settings.
2. **Calibration parameters only live spend can reveal:** listed as C1–C8, each with a pre-written update rule. They
   are measured on the **dev split only** (Task 5), applied by those rules, and frozen at the `prereg-v1` tag
   (Task 7), before any test-split episode runs.
3. **Anything else** found after the freeze is a deviation: logged below, and any affected result is reported as
   exploratory.

### Power, computed before data

Simulated minimum detectable effect (80% power) for a paired difference in per-case success, 3 runs per case, with
case-level heterogeneity typical of tool-use evals (Beta-distributed case difficulty, effect on the logit scale):

| Comparison set | Cases | Baseline 60% | Baseline 80% | Baseline 90% |
|---|---:|---:|---:|---:|
| All test cases | 102 | 9.0 pp | 7.4 pp | 5.5 pp |
| Tool-using test cases | 82 | 10.1 pp | 8.2 pp | 6.1 pp |
| multi_step slice only | 20 | 19.8 pp | 16.0 pp | 11.7 pp |

(α = .05 two-sided; with a Holm step at α = .025 add about 0.6–1.8 pp.) **Consequence:** the design's original
experiment 4 metric (multi-step slice, 20 cases) can only detect effects of roughly 16–20 pp, so H4's primary metric
moves to all tool-using cases, and the multi-step slice becomes a pre-specified secondary (sign-off question Q2).
Effects smaller than about 8 pp will usually come out *inconclusive*, and the case study must say so rather than
read a non-significant difference as "no effect".

## Confirmatory hypotheses

All on the **test split** (102 cases), Claude models only, request settings as frozen below. The primary metric is
`task_success` from `evals/grade.py`: the ANSWER line matches every expected key, the database ends in the expected
state, no forbidden tool was called, and no tool was called on a no-tool case. Unit of analysis: the case, with its
3 runs averaged.

| ID | Family (Holm within) | Prediction | Primary metric | Case set | Tests |
|---|---|---|---|---|---:|
| H1 | model tier | Sonnet > Haiku; Opus > Sonnet; Opus > Haiku | task_success | all 102 | 3 |
| H2 | descriptions | full > one-line, for Haiku and for Sonnet | task_success | all 102 | 2 |
| H3 | toolbox size | 8 tools > 25 tools (17 decoys), for Haiku and for Sonnet | first_tool_correct | 82 tool-using | 2 |
| H4 | result format | JSON > prose results, for Haiku and for Sonnet | task_success | 82 tool-using | 2 |

### Decision rule

For each test, Δ = predicted-better arm minus the other arm (percentage points of per-case success).
SESOI (smallest effect size of interest) = **5 pp**.

- **Supported:** Δ > 0 and Holm-adjusted two-sided sign-flip p < .05.
- **Refuted:** the 95% paired-bootstrap CI for Δ lies entirely below +5 pp. Either an effect of interest in the
  predicted direction is ruled out, or the effect goes the other way.
- **Inconclusive:** neither. Reported with its CI and the MDE above, never as "no difference".

A hypothesis with two or three tests (one per model or pair) is reported per test, not pooled. Precision: 10,000
bootstrap resamples and 10,000 sign flips, seed 0, resampling cases.

**Ceiling rule (pre-registered; it uses pilot data, decided now):** if a model's baseline arm scores ≥ 95% on that
hypothesis's primary metric in the dev pilot (Task 5), that model's test for that hypothesis is pre-declared
*ceiling-limited*. It still runs and is still reported, but a non-supported result is labelled ceiling-limited, not
refuted.

### Secondary outcomes (pre-specified; reported with 95% CIs, no hypothesis tests, no Holm)

S1. Every metric in `evals/grade.py` METRICS for each arm: first_tool_correct, sequence_correct, args_exact,
args_field_accuracy, answer_correct, clarification rate (ambiguity), over-clarification, over-calling (no_tool),
faked change (confirmation), redundant calls, calls per task. Plus refusal precision and recall, and the
validation-failure rate.
S2. H4 on the multi_step slice alone (the design's original metric), reported with its MDE.
S3. H3 on task_success, and on over-calling in the no_tool slice.
S4. Per-slice task success for each arm.
S5. Cost per completed task and per successful task, including discarded-attempt spend, shown separately.
S6. Latency p50 and p95 per arm.

Everything else (error-type breakdowns, transcript reading, the open-weight model, effort levels other than medium)
is **exploratory** and labelled that way.

### Exclusions and missing data

- An **incomplete episode** is one that ended in an API or harness exception (`error` set in `episodes.jsonl`). It
  is retried up to 2 times in the run, then by `--resume` until none remain or 3 resume passes have run. Every
  attempt stays in `episodes.jsonl` and its spend counts toward cost.
- An episode that **completes** is graded as is, including `stop_reason: refusal`, `max_tokens` and `max_turns`.
  Those are model behaviour, scored as failures and counted separately in S1.
- Per comparison, a case is included if it has at least one complete run in both arms. If more than 2% of an arm's
  episodes are still incomplete after the resume passes, the arm is marked *degraded* in every table and a deviation
  is logged.

### Frozen request settings

Model IDs `claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5` (first-party API). Effort `medium` for every
model, set explicitly. Thinking left at the model default, which is adaptive. `tool_choice: auto`. Top-level prompt
caching. No server-side refusal fallback. `max_tokens` 16,000, `max_turns` 15 (unless changed by C4 before the
freeze). Strict tool schemas off. System prompt and ANSWER-line vocabulary as in `agent/harness.py` at the freeze
commit. Known caveat, reported in Limitations: effort levels are calibrated per model, so `medium` is the same
setting but not the same depth of reasoning across models.

## Calibration parameters (dev pilot only; each with a pre-written update rule)

| ID | Parameter | Measured in Task 5 as | Update rule (applied in Task 6, to every arm alike) |
|---|---|---|---|
| C1 | cost per arm | measured tokens per episode → `python -m evals.experiments` estimate for test | If the test estimate fits the budget, proceed. If not, stop and return to the user before spending; any arm dropped is a deviation. Arms are never cut silently. |
| C2 | concurrency | 429s and retry-after counts | Lower `--concurrency` until arms complete with < 1% incomplete. Doesn't affect results. |
| C3 | incomplete-episode rate | `incomplete_episodes` in each pilot summary | If > 2% in any arm, find the cause (bug versus API) and fix bugs before the freeze. |
| C4 | `max_tokens` / `max_turns` | share of episodes stopping at `max_tokens` or `max_turns` | If > 1% in any arm, raise the limit for all arms (16k → 32k with streaming; 15 → 25 turns). |
| C5 | ANSWER-line format | `answer_parsed` per arm | If < 97% in any arm and the cause is format (not behaviour), one revision of the ANSWER instruction is allowed, applied to all arms. No second revision. |
| C6 | refusal stops | episodes with `stop_reason: refusal` | Can't be changed (no fallback, by design). If > 2% for a model, it is reported in Limitations with the categories. |
| C7 | ceiling | baseline arm ≥ 95% on a primary metric | Marks that model's test ceiling-limited (see Ceiling rule). |
| C8 | wall time per arm | `wall_s` | Used only to cost the optional open-weight arm. |

**Not calibrated on the pilot (the post-hoc risks this plan rules out):** tool descriptions, tool schemas, the case
set, grading rules, metric definitions and the effort level. The dev split was designed for tuning descriptions; this
plan **does not tune descriptions** (sign-off question Q3), so experiment 2 compares the descriptions as they
stand today.

## Data sources

- `evals/cases/test.jsonl`: 102 held-out cases. On disk; sha256 recorded at the freeze. Not run by any model before
  Task 8.
- `evals/cases/dev.jsonl`: 98 cases. On disk; used only for the smoke test and pilot (Tasks 4–5).
- `data/claims.db`: synthetic system of record. On disk; reproducibility checked by `make data-check`.
- `evals/cases/review.md`: the hand-review sheet for all 200 cases. 0 of 200 reviewed so far.
- Anthropic API: needs a credential saved to this environment. Not configured yet.
- Optional: Qwen3-8B on Modal (`deploy/modal_llm.py`). Not deployed; exploratory only.

## Budget

Heuristic estimates (±50%): smoke test ≤ $0.10, dev pilot ≈ $13, test runs ≈ $39. Proposed hard caps: pilot
`--max-cost 20`, test `--max-cost 60`, **total cap $80** (sign-off question Q4). C1 replaces the test estimate
with measured tokens before any test spend.

## Sign-off questions

Pre-registration needs an explicit answer to each; the plan text above already reflects the recommended answer.

- **Q1.** Are H1–H4 and the decision rule (SESOI 5 pp, Holm within family, the ceiling rule) confirmed as written?
- **Q2.** H4's primary metric: all 82 tool-using cases (recommended, MDE about 8 pp), or the multi_step slice as
  originally designed (MDE about 16–20 pp)?
- **Q3.** Use the dev split for calibration only (recommended), or also for one round of description tuning before
  the freeze?
- **Q4.** Total spend cap: $80 (pilot $20 + test $60), or a different figure?

## Tasks

### Task 1: Finish the analysis infrastructure (no spend)
**Files:** `agent/prices.py`, `evals/grade.py`, `evals/run.py`, `evals/experiments.py`, `evals/compare.py`,
`evals/report.py`, `tests/test_eval.py`, `tests/test_runner.py`, `tests/test_compare.py`, `tests/test_report.py`

- [x] Per-model cache-read prices (Opus 5.5 $0.20, Sonnet 5.5 $0.10, Haiku 5.5 $0.01 per MTok) in `agent/prices.py`
- [ ] `grade.py`: grade the last complete attempt per (case, run); mark incomplete; metrics exclude incomplete;
      total cost includes every attempt; summary gains `complete`, `incomplete_episodes`, `n_missing_episodes`
- [ ] `run.py`: per-episode retries (`--retries 2`, backoff); every attempt appended with an `attempt` index
- [ ] `run.py`: `--max-cost` stops cleanly (no new episodes start; folder graded and marked `status: stopped`)
- [ ] `run.py`: `--resume <dir>` runs only missing or incomplete (case, run) pairs; refuses if the case file's sha256
      changed; selected case IDs stored in `config.json`
- [ ] `experiments.py`: reuse only complete runs; resume partial runs with a matching key; estimate cost for the
      remaining share only; stop the sequence when a run stops on cost
- [ ] `compare.py`: paired bootstrap CI and sign-flip p over cases common to both arms; Holm within a family; the
      three-outcome decision with SESOI 5 pp; the ceiling flag; CLI `python -m evals.compare A B --metric ...`
- [ ] `report.py`: confirmatory table (H1–H4: Δ, 95% CI, raw and Holm p, decision) written to
      `docs/figures/confirmatory.md` and included in the results section; degraded and ceiling labels shown
- [ ] Tests: retry then success is graded on the success; cost stop then resume completes the run with no duplicate
      (case, run); compare gives Δ = 0 and p = 1 on identical runs and the right sign on a known shift; Holm order
- [ ] `make ci-fast` green

### Task 2: Pre-registration guards (no spend)
**Files:** `evals/run.py`, `agent/harness.py`, `tests/test_runner.py`

- [ ] `run.py` refuses `--split test` on a dirty working tree (no override flag) and records the SDK versions
      (`anthropic`, `mcp`) and Python version in `config.json`
- [ ] `run.py` with `--split test` refuses to start unless `HEAD` carries the `prereg-v1` tag (override only by
      logging a deviation, through `--deviation "<text>"`, which is written into `config.json`)
- [ ] Harness records `response.model` per turn, so a served-model change is visible in the data
- [ ] `make ci-fast` green

### Task 3: Hand-review the 200 cases (user or a second person; no spend)
**Files:** `evals/cases/review.md`

- [ ] single_lookup (40) and distractor (10)
- [ ] argument_extraction (35)
- [ ] multi_step (40)
- [ ] ambiguity (20) and no_tool (15)
- [ ] permission (25) and confirmation (15)
- [ ] Any disagreement is fixed in `evals/build_cases.py` (never by hand-editing the JSONL), then `make cases-check`
      is green. Every fix is listed in the Deviations Log only if it lands after sign-off.

### Task 4: Credential and smoke test (≤ $0.10)
**Files:** `results/<stamp>-claude-haiku-5-5-dev-smoke/`

- [ ] Save the Anthropic credential to this environment (secure form; never pasted in chat)
- [ ] `python -m evals.run --model claude-haiku-5-5 --split dev --limit 10 --max-cost 0.5 --tag smoke`
- [ ] Check: no 4xx errors, cache reads > 0 from turn 2, `answer_parsed` ≥ 9/10, cost within 3× the estimate

### Task 5: Dev pilot of every arm (≈ $13, cap $20)
**Files:** `results/*-dev/`, `results/pilot-calibration.md`

- [ ] `python -m evals.experiments --split dev --runs 1 --run --max-cost 20`; resume until complete
- [ ] Write `results/pilot-calibration.md`: C1–C8 measured per arm, and the rule each one triggers
- [ ] Recompute the test-split estimate with measured tokens (`python -m evals.experiments`) for C1
- [ ] Read 10 failing transcripts per model to separate harness or grader bugs from model behaviour; list them

### Task 6: Apply calibration (no spend unless a fix needs a pilot re-run)
**Files:** as named by each triggered rule; `input/ideas/model-comparison-plan.md` (this file)

- [ ] Apply only the updates C1–C8 call for, plus bug fixes found in Task 5. Grader or harness bug fixes re-grade
      or re-run the affected pilot arms.
- [ ] Record each applied change and its trigger under "Calibration applied" below
- [ ] `make ci` green (full: data, cases, schemas)

### Task 7: Freeze
**Files:** this file's frontmatter; git tag `prereg-v1`

- [ ] Commit; `git tag prereg-v1`; push the branch and the tag
- [ ] Fill `freeze:` in the frontmatter (tag, commit, both case-file sha256s, SDK versions); commit
      (a frontmatter-only change after the tag is allowed)

### Task 8: Test runs (≈ $39 heuristic; cap $60)
**Files:** `results/*-test/`, `results/experiments.json`

- [ ] `python -m evals.experiments --run --max-cost 60` on the tag; resume until complete or 3 passes
- [ ] All arms finish within 7 days of the first test episode
- [ ] Check every arm: `complete: true`, git_commit = the frozen commit (not dirty), case sha matches the frontmatter

### Task 9: Confirmatory analysis
**Files:** `docs/figures/confirmatory.md`, `docs/figures/*`, `results/experiments.json`

- [ ] `python -m evals.report`; check the confirmatory table against `python -m evals.compare` for one test by hand
- [ ] Record each H1–H4 test as supported, refuted, inconclusive or ceiling-limited, exactly as the rule gives

### Task 10: Write up
**Files:** `docs/case-study.qmd`

- [ ] Results: confirmatory table first, then secondary outcomes, then exploratory material, labelled as such
- [ ] Limitations: MDE table, effort caveat, refusal counts (C6), the ANSWER-line instruction, degraded arms
- [ ] Deviations: copy the Deviations Log

## Verification

The project is complete when:

- [ ] `make ci` passes at the `prereg-v1` tag
- [ ] `evals/cases/review.md` shows 200 of 200 reviewed
- [ ] `results/pilot-calibration.md` exists, covers C1–C8, and every triggered rule is listed under "Calibration
      applied"
- [ ] Each of the 9 test arms has `summary.json` with `complete: true`, ≤ 2% incomplete episodes, and the frozen
      commit and case sha
- [ ] `docs/figures/confirmatory.md` gives a decision for all 9 confirmatory tests (H1: 3, H2: 2, H3: 2, H4: 2)
- [ ] Total spend ≤ the cap confirmed at sign-off, read from the summed `cost.total_usd`
- [ ] `docs/case-study.qmd` renders and has no placeholder Results section

## Calibration applied

(Filled in Task 6. One line per change: parameter, measured value, rule, change made, commit.)

## Deviations Log

This repo has no research-project scaffold, so the log lives here, not in `knowledge/_meta/log.md`.

- **D0 (2026-12-07, before sign-off):** no `input/ideas/<slug>-design.md`. The approved design is the existing
  `docs/eval.md`, `evals/experiments.py` and `docs/case-study.qmd`. Two changes from that design are proposed here,
  before any data: H4's primary metric moves from the multi_step slice to all tool-using cases (power), and the dev
  split is used for calibration only, not description tuning.
