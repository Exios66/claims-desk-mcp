# Convenience wrappers. CI itself is ci/run.sh (POSIX sh); these targets only call it.
.PHONY: help install test lint ci ci-fast ci-container schemas schemas-update data data-check cases cases-check eval-oracle eval-haiku or-check eval-openrouter-smoke eval-openrouter report-openrouter experiments report architecture demo-check oauth-check audit hooks clean

PY ?= python3

help:  ## list targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*## /\t/' | expand -t 18

install:  ## editable install with every extra except deploy
	$(PY) -m pip install -e '.[dev,data,eval,report,telemetry]'

test:  ## pytest in the current environment
	$(PY) -m pytest

lint:  ## ruff check
	$(PY) -m ruff check src tests data ci agent evals deploy docs scripts

ci:  ## full local CI: clean checkout of HEAD, every Python found, all stages
	sh ci/run.sh

ci-fast:  ## quick CI on the working tree with the current Python (no data rebuild)
	sh ci/run.sh --fast

ci-container:  ## full CI inside python:<ver>-slim images (docker or podman)
	sh ci/run.sh --container

schemas:  ## check the tool contract against ci/tool_schemas.json
	$(PY) ci/check_schemas.py

schemas-update:  ## accept a deliberate tool contract change
	$(PY) ci/check_schemas.py --update

data:  ## rebuild data/claims.db from the committed SynthETIC outputs
	$(PY) data/build.py db

data-check:  ## confirm the committed database is reproducible
	$(PY) ci/check_data.py

cases:  ## regenerate the eval cases from the database
	$(PY) evals/build_cases.py

cases-check:  ## eval cases regenerate identically and verify against live tool output
	$(PY) ci/check_cases.py

eval-oracle:  ## run the eval with the model-free oracle (expects 100%, costs nothing)
	$(PY) -m evals.run --backend oracle --split all

eval-haiku:  ## first real run: Claude Haiku 5.5 on the dev split (needs ANTHROPIC_API_KEY)
	$(PY) -m evals.run --model claude-haiku-5-5 --split dev --runs 1 --max-cost 2

# OpenRouter comparison: Haiku 5.5 vs Qwen4 35B A3B, one code path for both, plus an optional third model
# (OR_THIRD, a chat model that can call tools; Decisions API models can't). Needs OPENROUTER_API_KEY.
# *_PROVIDER pins a provider (OpenRouter slug, fallbacks off); empty lets OpenRouter pick among those that
# support tool calling. Results land in results/openrouter-<smoke|full>-<haiku|qwen|third>/.
OR_HAIKU ?= anthropic/claude-haiku-5.5
OR_QWEN ?= qwen/qwen4-35b-a3b
OR_THIRD ?=
HAIKU_PROVIDER ?= anthropic
QWEN_PROVIDER ?=
THIRD_PROVIDER ?=
OR_SPLIT ?= all
OR_RUNS ?= 3
OR_MAX_COST ?= 1.75
# One case from every slice, plus a second multi-step and a declined confirmation, so the smoke test touches
# every behaviour.
SMOKE_CASES ?= single_lookup-001,argument_extraction-001,multi_step-001,multi_step-002,ambiguity-001,\
	permission-001,confirmation-001,confirmation-010,no_tool-001,distractor-001

define or_run
	$(PY) -m evals.run --backend openrouter --model $(1) $(if $(2),--provider $(2)) --split $(3) --runs $(4) \
		--max-cost $(5) --out results/openrouter-$(6)-$(7)
endef

or-check:
	@test -n "$$OPENROUTER_API_KEY" || { echo "set OPENROUTER_API_KEY"; exit 1; }

eval-openrouter-smoke: or-check  ## one case per slice (10), 1 run per model on OpenRouter (about $0.05)
	$(call or_run,$(OR_HAIKU),$(HAIKU_PROVIDER),all --cases $(subst $(eval) ,,$(SMOKE_CASES)),1,0.25,smoke,haiku)
	$(call or_run,$(OR_QWEN),$(QWEN_PROVIDER),all --cases $(subst $(eval) ,,$(SMOKE_CASES)),1,0.25,smoke,qwen)
	$(if $(OR_THIRD),$(call or_run,$(OR_THIRD),$(THIRD_PROVIDER),all --cases $(subst $(eval) ,,$(SMOKE_CASES)),1,0.25,smoke,third))

eval-openrouter: or-check  ## full OpenRouter comparison, 200 cases x 3 runs per model (spends money)
	$(call or_run,$(OR_HAIKU),$(HAIKU_PROVIDER),$(OR_SPLIT),$(OR_RUNS),$(OR_MAX_COST),full,haiku)
	$(call or_run,$(OR_QWEN),$(QWEN_PROVIDER),$(OR_SPLIT),$(OR_RUNS),$(OR_MAX_COST),full,qwen)
	$(if $(OR_THIRD),$(call or_run,$(OR_THIRD),$(THIRD_PROVIDER),$(OR_SPLIT),$(OR_RUNS),$(OR_MAX_COST),full,third))

report-openrouter:  ## case-study figures from the full OpenRouter runs (THIRD_LABEL names the third model)
	$(PY) -m evals.report --runs results/openrouter-full-haiku results/openrouter-full-qwen \
		$(if $(OR_THIRD),results/openrouter-full-third --label '$(OR_THIRD)=$(or $(THIRD_LABEL),$(OR_THIRD))')

experiments:  ## dry run of the four experiments: plan and estimated cost (spends nothing)
	$(PY) -m evals.experiments

report:  ## case-study figures and tables from results/experiments.json
	$(PY) -m evals.report

architecture:  ## redraw the architecture diagram (light and dark)
	$(PY) docs/make_architecture.py

demo-check:  ## rehearse the demo's three steps without a model
	$(PY) scripts/demo_rehearsal.py

oauth-check:  ## end-to-end OAuth checks against a local Keycloak (see deploy/keycloak)
	$(PY) ci/check_oauth.py

audit:  ## summarize the server's audit log
	claims-desk-audit var/audit.jsonl

hooks:  ## run ci-fast before every git push
	git config core.hooksPath ci/hooks
	@echo "pre-push hook enabled (ci/hooks/pre-push); skip once with git push --no-verify"

clean:  ## remove CI scratch and reports
	rm -rf .ci
