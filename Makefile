# Convenience wrappers. CI itself is ci/run.sh (POSIX sh); these targets only call it.
.PHONY: help install test lint ci ci-fast ci-container schemas schemas-update data data-check cases cases-check eval-oracle eval-haiku eval-smoke experiments report site architecture demo-check oauth-check audit hooks clean

PY ?= python3
QUARTO ?= quarto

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

MODEL ?= qwen/qwen3.7-flash
eval-smoke:  ## plan Task 4 smoke test of one roster model (MODEL=...): 3 dev cases, capped at $0.25
	$(PY) -m evals.run --backend openrouter --model $(MODEL) --split dev --limit 3 --runs 1 --tag smoke --max-cost 0.25

experiments:  ## dry run of the four experiments: plan and estimated cost (spends nothing)
	$(PY) -m evals.experiments

report:  ## case-study figures and tables from results/experiments-test.json
	$(PY) -m evals.report

site:  ## render the case study to docs/index.html, one self-contained file for GitHub Pages (needs Quarto)
	rm -rf .site-build && cp -r docs .site-build
	cd .site-build && $(QUARTO) render case-study.qmd -M embed-resources:true
	cp .site-build/case-study.html docs/index.html && rm -rf .site-build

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
