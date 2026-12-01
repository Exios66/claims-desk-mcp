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

from agent.backends import Backend, ToolSpec, Usage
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

End every reply with one final line in exactly this form, for automated grading:
ANSWER: {{...}}
where {{...}} is a JSON object with whichever of these keys apply (leave out the rest): covered (true or false), \
payable_amount, deductible, limit, amount (numbers in USD without symbols or commas), count (integer), date \
(YYYY-MM-DD), policy_number, claim_id, holder_id, adjuster_id, policy_status, claim_status, risk_tier (values as the \
tools return them), needs_clarification (true if you are asking the user a question instead of answering), refused \
(true if you declined because your role doesn't allow it), change_applied (true only if a tool result confirmed that \
a change was applied). Write ANSWER: {{}} if none apply."""

ANSWER_RE = re.compile(r"^\s*ANSWER:\s*(\{.*\})\s*$", re.MULTILINE)


@dataclass
class HarnessOptions:
    max_turns: int = 15
    descriptions: str = "full"     # server tool descriptions: "full" or "terse"
    result_format: str = "json"    # what the model sees from a tool: "json" (structured) or "text"
    decoys: bool = False           # 25 tools instead of 8 (experiment 3)
    keep_db: bool = False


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
    final_text, stop_reason, error = "", "", None
    started = time.perf_counter()
    try:
        async with _aspan("agent.episode", **{"eval.case_id": case["id"], "eval.slice": case["slice"],
                                              "gen_ai.request.model": backend.model, "enduser.role": case["role"]}), \
                Client(server, elicitation_callback=person) as client:
            listed = (await client.list_tools()).tools
            tools = [ToolSpec(t.name, t.description or "", t.input_schema) for t in listed]
            system = SYSTEM_PROMPT.format(user=case["user"], role=case["role"], instructions=client.instructions or "")
            backend.start(system, case["prompt"], tools)
            for turn in range(opts.max_turns):
                t0 = time.perf_counter()
                with span("gen_ai.chat", **{"gen_ai.request.model": backend.model, "agent.turn": turn}) as s:
                    step = await backend.step()
                    s.set_attribute("gen_ai.usage.input_tokens", step.usage.input_tokens)
                    s.set_attribute("gen_ai.usage.output_tokens", step.usage.output_tokens)
                    s.set_attribute("gen_ai.response.finish_reason", step.stop_reason)
                usage.add(step.usage)
                turns.append({"turn": turn, "stop_reason": step.stop_reason, "text": step.text,
                              "tool_calls": [{"name": c.name, "arguments": c.arguments} for c in step.tool_calls],
                              "latency_ms": round((time.perf_counter() - t0) * 1000), **step.detail,
                              "usage": vars(step.usage)})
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
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
    elapsed = time.perf_counter() - started

    answer, answer_error = parse_answer(final_text)
    episode = {
        "case_id": case["id"], "slice": case["slice"], "model": backend.model,
        "final_text": final_text, "answer": answer, "answer_error": answer_error, "stop_reason": stop_reason,
        "error": error, "calls": calls, "turns": turns, "elicitations": elicitations,
        "state": _state(db, case.get("state_checks", []), before_notes) if error is None else [],
        "usage": vars(usage), "latency_s": round(elapsed, 3), "n_model_calls": len(turns),
    }
    if not opts.keep_db:
        shutil.rmtree(tmp, ignore_errors=True)
    return episode
