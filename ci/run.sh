#!/bin/sh
# Local CI for claims-desk-mcp. No hosted CI service: this script is the CI.
#
# It emulates a hosted runner as closely as a laptop can:
#   * checkout   - tests a clean export of the commit (git archive HEAD), not your working tree
#   * clean env  - runs every step under `env -i` with a fresh HOME, CI=true, UTC and C.UTF-8,
#                  so developer settings (CLAIMS_*, PYTHONPATH, virtualenvs) cannot leak in
#   * fresh venv - per Python version, installed from pyproject.toml like a first-time setup
#   * matrix     - every Python version requested, fail-fast within a job, not across jobs
#   * artifacts  - logs, JUnit XML and a summary under .ci/reports/<run-id>/
#   * container  - optional: the same jobs inside stock python:<ver>-slim images (docker or podman)
#
# Usage: ci/run.sh [options]
#   --python "3.11 3.12 3.13"   versions to test (default: every python3.11+ found on PATH)
#   --stages "lint schemas test cases demo data oauth"   stages to run (default: all seven)
#   --source commit|worktree    commit = git archive HEAD (default); worktree = include uncommitted files
#   --fast                      current python3 only, worktree source, skip the data stage
#   --container                 run each job in python:<ver>-slim (needs docker or podman)
#   --engine docker|podman      container engine (default: whichever is found)
#   --keep                      keep the scratch checkout and venvs after the run
#   -h, --help                  show this help
#
# Stages:
#   lint     ruff check (rules pinned in pyproject.toml)
#   schemas  tool contract: valid JSON Schema 2020-12, matches ci/tool_schemas.json
#   test     pytest, JUnit XML report
#   cases    eval cases regenerate identically and verify against live tool output
#   demo     rehearse the demo steps against the server (no model)
#   data     rebuild data/claims.db from the committed staging CSVs and compare contents
#   oauth    end-to-end OAuth checks against a local Keycloak; reported as "skip" when none is running
#
# Exit status is non-zero if any job failed.

set -u

ROOT=$(cd "$(dirname "$0")/.." && pwd)
PYTHONS=""
STAGES="lint schemas test cases demo data oauth"
SOURCE="commit"
CONTAINER=0
ENGINE=""
KEEP=0
IN_CONTAINER=0

usage() { sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
  case "$1" in
    --python) PYTHONS="$2"; shift 2 ;;
    --stages) STAGES="$2"; shift 2 ;;
    --source) SOURCE="$2"; shift 2 ;;
    --fast) PYTHONS="current"; SOURCE="worktree"; STAGES="lint schemas test cases demo"; shift ;;
    --container) CONTAINER=1; shift ;;
    --engine) ENGINE="$2"; shift 2 ;;
    --keep) KEEP=1; shift ;;
    --in-container) IN_CONTAINER=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ci: unknown option $1" >&2; usage >&2; exit 2 ;;
  esac
done

case "$SOURCE" in commit|worktree) ;; *) echo "ci: --source must be commit or worktree" >&2; exit 2 ;; esac
for s in $STAGES; do
  case "$s" in lint|schemas|test|cases|demo|data|oauth) ;; *) echo "ci: unknown stage $s" >&2; exit 2 ;; esac
done

RUN_ID=$(date -u +%Y%m%dT%H%M%SZ)
REPORTS=${CI_REPORTS_DIR:-$ROOT/.ci/reports/$RUN_ID}
SCRATCH=${CI_SCRATCH_DIR:-$ROOT/.ci/work/$RUN_ID}
mkdir -p "$REPORTS" "$SCRATCH"
SUMMARY="$REPORTS/summary.txt"
: > "$SUMMARY"

say() { printf '%s\n' "$*" | tee -a "$SUMMARY"; }

# ---------------------------------------------------------------- python versions

find_pythons() {
  found=""
  for v in 3.11 3.12 3.13 3.14; do
    if command -v "python$v" >/dev/null 2>&1; then found="$found $v"; fi
  done
  if [ -z "$found" ]; then
    found=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
  fi
  # shellcheck disable=SC2086  # unquoted on purpose: trims the leading space
  echo $found
}

if [ "$PYTHONS" = "current" ]; then
  PYTHONS=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
elif [ -z "$PYTHONS" ]; then
  if [ "$CONTAINER" = 1 ]; then PYTHONS="3.11 3.12 3.13"; else PYTHONS=$(find_pythons); fi
fi

# ---------------------------------------------------------------- checkout

checkout() {
  dest="$1"
  mkdir -p "$dest"
  if [ "$IN_CONTAINER" = 1 ]; then
    (cd "$ROOT" && tar -cf - .) | (cd "$dest" && tar -xf -)
  elif [ "$SOURCE" = "commit" ]; then
    if [ -n "$(cd "$ROOT" && git status --porcelain --untracked-files=no)" ]; then
      say "note: uncommitted changes are NOT tested (source=commit). Use --source worktree to include them."
    fi
    (cd "$ROOT" && git archive --format=tar HEAD) | (cd "$dest" && tar -xf -)
  else
    # shellcheck disable=SC2016  # the inner script is single-quoted on purpose
    (cd "$ROOT" && git ls-files -z --cached --others --exclude-standard \
      | xargs -0 sh -c 'for f; do [ -e "$f" ] && printf "%s\n" "$f"; done' sh \
      | tar -cf - -T -) | (cd "$dest" && tar -xf -)
  fi
}

# ---------------------------------------------------------------- clean environment

# Pass through only what a hosted runner would have: a PATH, proxy and CA settings
# so installs work on networks that require them, and nothing else.
clean_env() {
  home="$1"; shift
  set -- PATH="$PATH" HOME="$home" CI=true LANG=C.UTF-8 LC_ALL=C.UTF-8 TZ=UTC TERM=dumb \
    PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1 "$@"
  for var in HTTP_PROXY HTTPS_PROXY NO_PROXY http_proxy https_proxy no_proxy \
             SSL_CERT_FILE SSL_CERT_DIR REQUESTS_CA_BUNDLE PIP_INDEX_URL PIP_EXTRA_INDEX_URL PIP_CERT; do
    eval "val=\${$var-}"
    if [ -n "$val" ]; then set -- "$var=$val" "$@"; fi
  done
  env -i "$@"
}

# ---------------------------------------------------------------- one job

run_stage() {  # run_stage <name> <logfile> <cmd...>
  name="$1"; log="$2"; shift 2
  start=$(date +%s)
  if "$@" > "$log" 2>&1; then
    rc=0; status="pass"
  else
    rc=$?; status="FAIL"
  fi
  # Exit 2 from an optional stage means its prerequisite (e.g. Keycloak) isn't there: skip, don't fail.
  if [ "$rc" = 2 ] && [ "$name" = "oauth" ]; then rc=0; status="skip"; fi
  secs=$(( $(date +%s) - start ))
  say "  $(printf '%-8s %-5s %4ss' "$name" "$status" "$secs")  $log"
  if [ "$rc" != 0 ]; then
    tail -n 25 "$log" | sed 's/^/    | /'
  fi
  return $rc
}

run_job() {  # run_job <python version>
  ver="$1"
  py=$(command -v "python$ver" 2>/dev/null || true)
  if [ -z "$py" ] && [ "$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')" = "$ver" ]; then
    py=$(command -v python3)
  fi
  if [ -z "$py" ]; then say "python $ver: not found, skipped"; return 1; fi

  job="$SCRATCH/py$ver"
  logs="$REPORTS/py$ver"
  mkdir -p "$logs" "$job/home"
  say "python $ver ($py)"

  run_stage checkout "$logs/checkout.log" checkout "$job/src" || return 1
  src="$job/src"
  venv="$job/venv"
  vpy="$venv/bin/python"
  extras="dev,eval,report"
  case " $STAGES " in *" data "*) extras="dev,eval,report,data" ;; esac

  run_stage setup "$logs/setup.log" clean_env "$job/home" sh -c \
    "cd '$src' && '$py' -m venv '$venv' && '$vpy' -m pip install -q --upgrade pip \
     && '$vpy' -m pip install -q -e '.[$extras]' && '$vpy' -m pip freeze" || return 1

  for stage in $STAGES; do
    case "$stage" in
      lint)    cmd="'$vpy' -m ruff check src tests data ci agent evals deploy docs scripts" ;;
      schemas) cmd="'$vpy' ci/check_schemas.py" ;;
      test)    cmd="'$vpy' -m pytest -p no:cacheprovider --junitxml='$logs/junit.xml'" ;;
      cases)   cmd="'$vpy' ci/check_cases.py" ;;
      demo)    cmd="'$vpy' scripts/demo_rehearsal.py" ;;
      data)    cmd="'$vpy' ci/check_data.py" ;;
      oauth)   cmd="'$vpy' ci/check_oauth.py" ;;
    esac
    run_stage "$stage" "$logs/$stage.log" clean_env "$job/home" sh -c "cd '$src' && $cmd" || return 1
  done
  return 0
}

# ---------------------------------------------------------------- container mode

run_container_job() {  # run_container_job <python version>
  ver="$1"
  job="$SCRATCH/py$ver"
  mkdir -p "$job" "$REPORTS/py$ver"
  say "python $ver (container python:$ver-slim via $ENGINE)"
  checkout "$job/src" >/dev/null
  # The image gets a read-only copy of the checkout and a writable reports folder. git is not
  # needed inside: the copy already is the clean checkout.
  "$ENGINE" run --rm \
    -v "$job/src:/src:ro" -v "$REPORTS/py$ver:/reports" \
    -e CI=true -e TZ=UTC \
    "python:$ver-slim" \
    sh -c "cp -r /src /work && cd /work && CI_REPORTS_DIR=/reports/in-container CI_SCRATCH_DIR=/tmp/ci \
           sh ci/run.sh --in-container --python $ver --stages '$STAGES'" \
    > "$REPORTS/py$ver/container.log" 2>&1
  rc=$?
  sed 's/^/  /' "$REPORTS/py$ver/in-container/summary.txt" 2>/dev/null | tee -a "$SUMMARY"
  [ "$rc" = 0 ] || tail -n 25 "$REPORTS/py$ver/container.log" | sed 's/^/    | /'
  return $rc
}

if [ "$CONTAINER" = 1 ]; then
  if [ -z "$ENGINE" ]; then
    for e in podman docker; do
      if command -v "$e" >/dev/null 2>&1 && "$e" info >/dev/null 2>&1; then ENGINE="$e"; break; fi
    done
  fi
  if [ -z "$ENGINE" ]; then
    echo "ci: --container needs a running docker or podman" >&2
    exit 2
  fi
fi

# ---------------------------------------------------------------- run the matrix

say "claims-desk-mcp CI  run=$RUN_ID  source=$SOURCE  stages='$STAGES'  python='$PYTHONS'"
if [ "$IN_CONTAINER" = 0 ]; then
  say "commit $(cd "$ROOT" && git rev-parse --short HEAD 2>/dev/null || echo unknown)"
fi

failed=""
for ver in $PYTHONS; do
  if [ "$CONTAINER" = 1 ]; then
    run_container_job "$ver" || failed="$failed $ver"
  else
    run_job "$ver" || failed="$failed $ver"
  fi
done

if [ "$KEEP" = 0 ] && [ "$IN_CONTAINER" = 0 ]; then
  rm -rf "$SCRATCH"
fi

if [ -n "$failed" ]; then
  say "FAILED on python:$failed   (reports: $REPORTS)"
  exit 1
fi
say "all jobs passed   (reports: $REPORTS)"
