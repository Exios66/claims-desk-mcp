# Convenience wrappers. CI itself is ci/run.sh (POSIX sh); these targets only call it.
.PHONY: help install test lint ci ci-fast ci-container schemas schemas-update data data-check hooks clean

PY ?= python3

help:  ## list targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*## /\t/' | expand -t 18

install:  ## editable install with dev and data extras
	$(PY) -m pip install -e '.[dev,data]'

test:  ## pytest in the current environment
	$(PY) -m pytest

lint:  ## ruff check
	$(PY) -m ruff check src tests data ci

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

hooks:  ## run ci-fast before every git push
	git config core.hooksPath ci/hooks
	@echo "pre-push hook enabled (ci/hooks/pre-push); skip once with git push --no-verify"

clean:  ## remove CI scratch and reports
	rm -rf .ci
