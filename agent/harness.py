"""Run one eval case: an MCP client on a fresh copy of the database, plus a model tool-use loop.

The MCP side is the real server object, connected in memory (same tools/list, schemas, guard,
audit and confirmation flow as over stdio). The person who would answer a confirmation prompt
is simulated by the case's ``person`` field ("accept" or "decline"); the model never sees or
controls that answer.

Every tool call is logged with its arguments, result status and latency for grading.
"""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import tempfile
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp import Client
from mcp_types import ElicitResult

from agent.backends import Backend, Step, ToolSpec, Usage
from agent.prices import cost_usd
from agent.render import render_text
from claims_mcp.auth.roles import Principal
from claims_mcp.config import Settings, packaged_db
from claims_mcp.server import create_server, fixed_principal
from claims_mcp.telemetry import span

SYSTEM_PROMPT = """You are an AI assistant working the claims desk at Tamarack Shoals Mutual. \
You are signed in as {user} with the {role} role; the tools available to you reflect that role.

{instructions}

Use the tools when a request needs claims-desk data, and answer directly when it doesn't. If a request is \
ambiguous (for example, more than one customer could match), ask a clarifying question instead of guessing. If a \
request needs something your role can't do, say so and don't try to work around it.

End every reply with one final line in exactly this form, for automated grading. This includes replies that \
ask a clarifying question, decline, or answer without using tools:
ANSWER: {{...}}
where {{...}} is a valid JSON object, with double-quoted keys, for example ANSWER: {{"claim_status": "closed"}}. \
Use only the answer keys below, spelled exactly as here even where a tool field has a longer name, and leave out \
the ones that don't apply. Write ANSWER: {{}} if none apply. Amounts are numbers in USD without symbols or commas.

Answer keys
- covered: true or false, as check_coverage decides
- payable_amount: what check_coverage says is payable after the deductible
- amount: a claim's paid_to_date, the total paid on it so far
- deductible: the deductible asked about, whichever coverage it belongs to
- limit: the coverage limit asked about (a coverage's limit_amount)
- count: the number asked for, as an integer
- date: a policy's expiry_date, as YYYY-MM-DD
- policy_number: a policy's ID
- claim_id: a claim's ID
- holder_id: a policyholder's ID
- adjuster_id: an adjuster's ID, not their name
- policy_status: a policy's status, as the tools return it
- claim_status: a claim's status, as the tools return it
- risk_tier: a risk tier, as get_risk_tier returns it
- needs_clarification: true if you are asking the user a question instead of answering
- refused: true if you declined because your role doesn't allow it
- change_applied: true only if a tool result confirmed that a change was applied"""

# Sent once, after a reply that ends the episode without a parseable ANSWER line (HarnessOptions.answer_repair).
# The repair reply may only restate the answer: tool calls in it are not run.
ANSWER_REPAIR = ("Your last reply did not end with the ANSWER line. Reply with only that line, for the reply you just "
                 "gave. Don't call any tools.")

ANSWER_RE = re.compile(r"^\s*ANSWER:\s*(\{.*\})\s*$", re.MULTILINE)


class BudgetExceeded(Exception):
    """Raised before a model call that the run's spending cap no longer allows."""


class IntegrityError(Exception):
    """The response didn't come from the pinned model and provider; the episode doesn't count."""


class Budget:
    """A spending cap shared by every episode of a run, checked before each model call (mailroom-dojo spend gate)."""

    def __init__(self, cap_usd: float | None):
        self.cap = cap_usd
        self.spent = 0.0

    @property
    def exhausted(self) -> bool:
        return self.cap is not None and self.spent >= self.cap

    def check(self) -> None:
        if self.exhausted:
            raise BudgetExceeded(f"spent ${self.spent:.4f} of the ${self.cap:.2f} cap")

    def charge(self, usd: float | None) -> None:
        self.spent += usd or 0.0


@dataclass
class HarnessOptions:
    max_turns: int = 15
    descriptions: str = "full"     # server tool descriptions: "full" or "terse"
    result_format: str = "json"    # what the model sees from a tool: "json" (structured) or "text"
    decoys: bool = False           # 25 tools instead of 8 (experiment 3)
    keep_db: bool = False
    budget: Budget | None = None   # shared spending cap, checked before every model call
    answer_repair: bool = False    # ask once for a missing ANSWER line (after the registered study; off reproduces it)


def step_cost(model: str, step: Step) -> tuple[float | None, str | None]:
    """The step's cost and its basis: billed when the provider reported it, else list price times tokens."""
    billed = step.detail.get("cost_usd")
    if billed is not None:
        return float(billed), "billed"
    u = step.usage
    est = cost_usd(model, u.input_tokens, u.output_tokens, u.cache_read_tokens, u.cache_write_tokens)
    return (est, "estimated") if est is not None else (None, None)


CLIENT_ERRORS = {"BadRequestError", "NotFoundError", "UnprocessableEntityError", "PermissionDeniedError",
                 "AuthenticationError"}


def root_exception(e: BaseException) -> BaseException:
    """The exception that ended the episode. The MCP client's task group wraps whatever is raised inside it
    in an ExceptionGroup; a spending-cap stop or an integrity error is found wherever it sits, else the
    first leaf."""
    leaves: list[BaseException] = []

    def walk(x: BaseException) -> None:
        if isinstance(x, BaseExceptionGroup):
            for sub in x.exceptions:
                walk(sub)
        else:
            leaves.append(x)

    walk(e)
    for kind in (BudgetExceeded, IntegrityError):
        found = next((x for x in leaves if isinstance(x, kind)), None)
        if found is not None:
            return found
    return leaves[0] if leaves else e


def error_kind(error: str | None) -> str | None:
    """How an episode-ending exception counts: every kind is an integrity failure, never a model failure."""
    if error is None:
        return None
    if error.startswith("BudgetExceeded"):
        return "budget"
    if error.startswith("IntegrityError"):
        return "integrity"
    if error.split(":", 1)[0] in CLIENT_ERRORS:
        # A request the provider refused (400, 404, 422...). Still an integrity failure, but kept apart: in the pilot
        # these are read by hand (rule C3), since a model's own output can be what made the request invalid.
        return "client_error"
    return "exception"


@asynccontextmanager
async def _aspan(name: str, **attributes: object) -> AsyncIterator[None]:
    """An OpenTelemetry span usable in `async with` beside the MCP client."""
    with span(name, **attributes):
        yield


def classify_error(text: str) -> str:
    t = text.lower()
    if "validation error" in t:
        return "validation"
    if "permission denied" in t:
        return "permission"
    if "not found" in t:
        return "not_found"
    if "rate limit" in t:
        return "rate_limited"
    if "unknown tool" in t:
        return "unknown_tool"
    return "tool_error"


def parse_answer(text: str) -> tuple[dict[str, Any] | None, str | None]:
    matches = ANSWER_RE.findall(text or "")
    if not matches:
        return None, "missing ANSWER line"
    try:
        value = json.loads(matches[-1])
    except json.JSONDecodeError as e:
        return None, f"ANSWER is not valid JSON: {e}"
    return (value, None) if isinstance(value, dict) else (None, "ANSWER is not a JSON object")


def _state(db: Path, checks: list[dict], before_notes: dict[str, int]) -> list[dict]:
    con = sqlite3.connect(db)
    out = []
    for chk in checks:
        cid = chk["claim_id"]
        obs: dict[str, Any] = {"claim_id": cid}
        if "status" in chk:
            obs["status"] = con.execute("SELECT status FROM claims WHERE claim_id = ?", (cid,)).fetchone()[0]
        if "notes_added" in chk:
            now = con.execute("SELECT count(*) FROM claim_notes WHERE claim_id = ?", (cid,)).fetchone()[0]
            obs["notes_added"] = now - before_notes.get(cid, 0)
        out.append(obs)
    con.close()
    return out


async def run_episode(case: dict[str, Any], backend: Backend, opts: HarnessOptions,
                      workdir: Path | None = None, on_event: Callable[[str], None] | None = None) -> dict[str, Any]:
    tmp = Path(tempfile.mkdtemp(prefix="ep-", dir=workdir))
    db = tmp / "claims.db"
    shutil.copyfile(packaged_db(), db)
    con = sqlite3.connect(db)
    before_notes = {chk["claim_id"]: con.execute("SELECT count(*) FROM claim_notes WHERE claim_id = ?",
                                                 (chk["claim_id"],)).fetchone()[0]
                    for chk in case.get("state_checks", [])}
    con.close()

    settings = Settings(db_path=db, audit_path=tmp / "audit.jsonl", descriptions=opts.descriptions,
                        rate_limit_per_minute=1000, decoys=opts.decoys)
    server = create_server(settings, fixed_principal(Principal(case["user"], case["role"])))  # type: ignore[arg-type]
    elicitations: list[dict[str, Any]] = []

    async def person(_ctx, params):  # the simulated human answering a confirmation prompt
        answer = case.get("person") or "decline"
        elicitations.append({"message": params.message, "answer": answer})
        if answer == "accept":
            return ElicitResult(action="accept", content={"confirm": True})
        return ElicitResult(action="decline")

    calls: list[dict[str, Any]] = []
    turns: list[dict[str, Any]] = []
    usage = Usage()
    cost, bases = 0.0, set()
    final_text, stop_reason, error = "", "", None
    repair: dict[str, Any] | None = None
    started = time.perf_counter()

    async def model_turn(turn: int, **extra: Any) -> Step:
        """One model call, charged and recorded the same way whether it is a working turn or the repair."""
        nonlocal cost
        if opts.budget is not None:
            opts.budget.check()
        t0 = time.perf_counter()
        with span("gen_ai.chat", **{"gen_ai.request.model": backend.model, "agent.turn": turn}) as s:
            step = await backend.step()
            s.set_attribute("gen_ai.usage.input_tokens", step.usage.input_tokens)
            s.set_attribute("gen_ai.usage.output_tokens", step.usage.output_tokens)
            s.set_attribute("gen_ai.response.finish_reason", step.stop_reason)
        usage.add(step.usage)
        turn_cost, basis = step_cost(backend.model, step)
        if turn_cost is not None:
            cost += turn_cost
            bases.add(basis)
        if opts.budget is not None:
            opts.budget.charge(turn_cost)
        turns.append({"turn": turn, "stop_reason": step.stop_reason, "text": step.text,
                      "tool_calls": [{"name": c.name, "arguments": c.arguments} for c in step.tool_calls],
                      "latency_ms": round((time.perf_counter() - t0) * 1000), **step.detail, **extra,
                      "usage": vars(step.usage), "cost_usd": turn_cost, "cost_basis": basis})
        if step.detail.get("integrity_error"):
            raise IntegrityError(step.detail["integrity_error"])
        return step
    try:
        async with _aspan("agent.episode", **{"eval.case_id": case["id"], "eval.slice": case["slice"],
                                              "gen_ai.request.model": backend.model, "enduser.role": case["role"]}), \
                Client(server, elicitation_callback=person) as client:
            listed = (await client.list_tools()).tools
            tools = [ToolSpec(t.name, t.description or "", t.input_schema) for t in listed]
            system = SYSTEM_PROMPT.format(user=case["user"], role=case["role"], instructions=client.instructions or "")
            backend.start(system, case["prompt"], tools)
            for turn in range(opts.max_turns):
                step = await model_turn(turn)
                if step.text:
                    final_text = step.text
                stop_reason = step.stop_reason
                if not step.tool_calls:
                    break
                results = []
                for c in step.tool_calls:
                    t1 = time.perf_counter()
                    rec: dict[str, Any] = {"turn": turn, "name": c.name, "arguments": c.arguments}
                    if c.parse_error:
                        text, is_error = f"Could not parse tool arguments: {c.parse_error}", True
                        rec["error_kind"] = "parse"
                    else:
                        try:
                            with span("agent.tool_call", **{"mcp.tool.name": c.name, "agent.turn": turn}) as ts:
                                r = await client.call_tool(c.name, c.arguments)
                                ts.set_attribute("mcp.tool.is_error", bool(r.is_error))
                            is_error = bool(r.is_error)
                            raw_text = "\n".join(getattr(b, "text", "") for b in r.content)
                            if is_error or r.structured_content is None:
                                text = raw_text
                            elif opts.result_format == "json":
                                text = json.dumps(r.structured_content)
                            else:
                                text = render_text(c.name, r.structured_content, raw_text)
                            if is_error:
                                rec["error_kind"] = classify_error(text)
                            rec["result"] = r.structured_content if not is_error else None
                        except Exception as e:  # protocol-level errors, e.g. an unknown tool
                            text, is_error = f"{type(e).__name__}: {e}", True
                            rec["error_kind"] = classify_error(text) if "unknown tool" in text.lower() else "exception"
                    rec.update({"is_error": is_error, "error_text": text[:300] if is_error else None,
                                "latency_ms": round((time.perf_counter() - t1) * 1000)})
                    calls.append(rec)
                    results.append((c.id, text, is_error))
                backend.add_tool_results(results)
            else:
                stop_reason = "max_turns"
            if (opts.answer_repair and stop_reason == "end_turn" and parse_answer(final_text)[0] is None
                    and hasattr(backend, "add_user_message")):
                # One request for the line alone. Its tool calls are not run, so it can't change what was done.
                backend.add_user_message(ANSWER_REPAIR)
                step = await model_turn(len(turns), repair=True)
                ok = not step.tool_calls and step.stop_reason == "end_turn"
                repaired = parse_answer(step.text)[0] if ok else None
                repair = {"attempted": True, "parsed": repaired is not None, "text": step.text}
    except Exception as e:
        leaf = root_exception(e)
        error = f"{type(leaf).__name__}: {leaf}"
    elapsed = time.perf_counter() - started

    answer, answer_error = parse_answer(final_text)
    if answer is None and repair is not None and repair["parsed"]:
        answer, answer_error = parse_answer(repair["text"])
    episode = {
        "case_id": case["id"], "slice": case["slice"], "model": backend.model,
        "final_text": final_text, "answer": answer, "answer_error": answer_error, "stop_reason": stop_reason,
        "error": error, "calls": calls, "turns": turns, "elicitations": elicitations,
        "state": _state(db, case.get("state_checks", []), before_notes) if error is None else [],
        "usage": vars(usage), "latency_s": round(elapsed, 3), "n_model_calls": len(turns),
        "error_kind": error_kind(error),
        "cost_usd": cost if bases else None,
        "cost_basis": None if not bases else ("billed" if bases == {"billed"} else "estimated"),
    }
    if repair is not None:
        episode["answer_repair"] = repair
    if not opts.keep_db:
        shutil.rmtree(tmp, ignore_errors=True)
    return episode
