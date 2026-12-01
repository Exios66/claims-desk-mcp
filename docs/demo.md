# Demo runbook (about 2 minutes)

Rehearse first. This checks the data and the flow without a model:

```bash
python scripts/demo_rehearsal.py
```

## Setup

```bash
pip install -e '.[dev]'
```

Start `claude` in the repository and approve the two project servers from `.mcp.json`
(`claims-desk-adjuster` as ADJ-05, `claims-desk-supervisor` as SUP-01). For the trace view, run Jaeger
(`docker compose -f deploy/compose.yaml up -d jaeger`), install `.[telemetry]`, and set
`OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318` before starting `claude`. For a clean run, delete
`var/` first so the server copies a fresh database.

## 1. Coverage question, as an adjuster (about 50 s)

With only `claims-desk-adjuster` enabled, ask:

> Is the hail claim on Dana Ortiz's policy covered, and what's left after the deductible?

Expect `search_policyholders` → `list_claims` (both of her policies; the motor policy's claim is on
another adjuster's queue, so it doesn't show) → `check_coverage`. Answer: covered under rule R-H-HAIL,
$14,850 claimed, $1,000 deductible, **$13,850 payable**. Show the trace in Jaeger.

## 2. A write the role can't do (about 20 s)

> Close that claim.

`update_claim_status` isn't in the adjuster's tool list, so the agent should say it needs a supervisor.
If it calls the tool anyway, the server refuses and the audit log records `denied`.

## 3. The confirmation round trip, as a supervisor (about 40 s)

Switch to `claims-desk-supervisor` and ask:

> Approve CLM-2026-900001; the roof inspection confirms hail damage.

Claude Code shows the server's confirmation prompt. Accept it. Then show the audit trail:

```bash
claims-desk-audit var/audit.jsonl
```

```bash
grep '"type": "change"' var/audit.jsonl | tail -1
```

The change line has `before: under_review` and `after: approved`.

## 4. The eval (about 10 s)

Open the case study's Results section (`docs/case-study.qmd`, rendered) or `docs/figures/*-light.svg`.
