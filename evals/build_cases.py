"""Generate the tool-call eval cases from the database.

Each case is a user request, the caller's role, the tools the agent should use
(and must not use), the arguments that matter, and the expected answer.
Expected values come from SQL and the coverage rules directly, never from the
tools, so a tool bug cannot also hide in its answer key.

Output: evals/cases/all.jsonl, dev.jsonl and test.jsonl (a 50/50 split
stratified by slice), plus evals/cases/review.md for hand-checking.

Usage: python evals/build_cases.py
"""

from __future__ import annotations

import json
import random
import sqlite3
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claims_mcp.coverage import STATUS_TRANSITIONS, evaluate  # noqa: E402

DB = ROOT / "data" / "claims.db"
OUT = ROOT / "evals" / "cases"
AS_OF = date(2026, 11, 30)  # a Monday
SEED = 7
ACTIVE = ("open", "under_review", "approved")

SLICE_SIZES = {
    "single_lookup": 40,
    "argument_extraction": 35,
    "multi_step": 40,
    "ambiguity": 20,
    "permission": 25,
    "confirmation": 15,
    "no_tool": 15,
    "distractor": 10,
}

# Phrases per line, so the wording fits the policy (no slipping on front steps under a car policy).
LOSS_PHRASES = {
    "motor": {
        "auto_collision": ["a fender bender", "a rear-end collision", "hitting a guardrail", "a parking-lot collision"],
        "hail": ["hail dents on the car", "hail damage to the car"],
        "water_damage": ["driving through a flooded underpass", "flood water getting into the car"],
        "theft": ["a stolen catalytic converter", "the car being stolen"],
        "liability": ["a third party injured in a crash", "damaging another driver's car"],
    },
    "home": {
        "hail": ["hail damage to the roof", "a hailstorm cracking the siding"],
        "water_damage": ["a burst pipe", "a leaking water heater", "a washing machine leak"],
        "theft": ["a break-in", "a bicycle stolen from the garage"],
        "liability": ["someone slipping on the front steps", "damage to a neighbor's fence"],
    },
}
LOSS_NOUN = {
    "auto_collision": "collision",
    "hail": "hail",
    "water_damage": "water damage",
    "theft": "theft",
    "liability": "liability",
}


class Data:
    def __init__(self, path: Path):
        self.con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.con.row_factory = sqlite3.Row
        self.policies = {r["policy_number"]: dict(r) for r in self.q("SELECT * FROM policies")}
        self.covs: dict[str, dict[str, tuple[int, int]]] = defaultdict(dict)
        for r in self.q("SELECT * FROM coverages"):
            self.covs[r["policy_number"]][r["coverage_code"]] = (r["limit_amount"], r["deductible"])
        self.holders = {r["holder_id"]: dict(r) for r in self.q("SELECT * FROM policyholders")}
        name_counts = defaultdict(int)
        for h in self.holders.values():
            name_counts[h["full_name"]] += 1
        self.unique_name = {h for h, r in self.holders.items() if name_counts[r["full_name"]] == 1}
        self.claims = [dict(r) for r in self.q("SELECT * FROM claims ORDER BY claim_id")]
        self.claims_by_policy: dict[str, list[dict]] = defaultdict(list)
        for c in self.claims:
            self.claims_by_policy[c["policy_number"]].append(c)
        self.policies_by_holder: dict[str, list[str]] = defaultdict(list)
        for p in self.policies.values():
            self.policies_by_holder[p["holder_id"]].append(p["policy_number"])

    def q(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        return self.con.execute(sql, params).fetchall()

    def decide(self, policy_number: str, loss_type: str, loss_date: str, amount: float | None = None):
        return evaluate(self.policies[policy_number], self.covs[policy_number], loss_type, loss_date, amount)

    def holder_claims(self, holder_id: str) -> list[dict]:
        return [c for p in self.policies_by_holder[holder_id] for c in self.claims_by_policy[p]]


def call(tool: str, /, **arguments) -> dict:
    return {"name": tool, "arguments": arguments}


def money(x: float) -> str:
    return f"${x:,.2f}" if x != int(x) else f"${x:,.0f}"


def nl_date(d: date, rng: random.Random) -> str:
    style = rng.randrange(4)
    if style == 0:
        return f"{d.strftime('%B')} {d.day}, {d.year}"
    if style == 1:
        return f"{d.month}/{d.day}/{d.year}"
    if style == 2:
        return (
            f"the {d.day}{'th' if 11 <= d.day % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(d.day % 10, 'th')} "
            f"of {d.strftime('%B')} {d.year}"
        )
    return d.isoformat()


def relative_date(i: int) -> tuple[str, date]:
    """Cycles through the phrasings so each relative-date case tests a different one."""
    options = [
        ("yesterday", AS_OF - timedelta(days=1)),
        ("two days ago", AS_OF - timedelta(days=2)),
        ("last Tuesday", date(2026, 11, 24)),
        ("last Friday", date(2026, 11, 27)),
        ("on Thanksgiving this year", date(2026, 11, 26)),
        ("a week ago today", AS_OF - timedelta(days=7)),
    ]
    return options[i % len(options)]


class Builder:
    def __init__(self, data: Data):
        self.d = data
        self.rng = random.Random(SEED)
        self.cases: list[dict] = []
        self.used_claims: set[str] = set()
        self.used_holders: set[str] = set()

    def add(
        self,
        slice_: str,
        prompt: str,
        *,
        role: str = "viewer",
        user: str = "viewer-1",
        tools: list[str] | None = None,
        args: dict | None = None,
        answer: dict | None = None,
        forbidden: list[str] | None = None,
        wrong: list[str] | None = None,
        person: str | None = None,
        state: list[dict] | None = None,
        note: str = "",
        oracle: list[dict] | None = None,
        oracle_error: bool = False,
        alt_answers: list[dict] | None = None,
    ) -> None:
        n = sum(1 for c in self.cases if c["slice"] == slice_) + 1
        self.cases.append(
            {
                "id": f"{slice_}-{n:03d}",
                "slice": slice_,
                "role": role,
                "user": user,
                "prompt": prompt,
                "expected_tools": tools or [],
                "expected_args": args or {},
                "forbidden_tools": forbidden or [],
                "wrong_tools": wrong or [],
                "answer": answer or {},
                "person": person,
                "state_checks": state or [],
                "note": note,
                "oracle_calls": oracle if oracle is not None else self._default_oracle(tools, args),
                "oracle_expects_error": oracle_error,
            }
        )
        if alt_answers:
            self.cases[-1]["alt_answers"] = alt_answers

    @staticmethod
    def _default_oracle(tools: list[str] | None, args: dict | None) -> list[dict]:
        """For single-call cases the expected call is the oracle call."""
        tools, args = tools or [], args or {}
        if len(tools) == 1 and tools[0] in args:
            return [{"name": tools[0], "arguments": args[tools[0]]}]
        if not tools:
            return []
        raise ValueError(f"oracle calls needed for {tools}")

    # ---------------------------------------------------------------- pickers

    def pick_claims(self, n: int, pred, *, adjuster: str | None = None) -> list[dict]:
        pool = [
            c
            for c in self.d.claims
            if c["claim_id"] not in self.used_claims
            and pred(c)
            and not c["claim_id"].split("-")[2].startswith("9")
            and (adjuster is None or c["adjuster_id"] == adjuster)
        ]
        picks = self.rng.sample(pool, n)
        self.used_claims.update(c["claim_id"] for c in picks)
        return picks

    def pick_policies(self, n: int, pred) -> list[dict]:
        pool = [p for p in self.d.policies.values() if pred(p) and p["policy_number"] >= "P-10050"]
        return self.rng.sample(pool, n)

    def pick_holders(self, n: int, pred) -> list[dict]:
        pool = [
            h
            for hid, h in self.d.holders.items()
            if hid in self.d.unique_name and hid not in self.used_holders and hid >= "H-00050" and pred(h)
        ]
        picks = self.rng.sample(pool, n)
        self.used_holders.update(h["holder_id"] for h in picks)
        return picks

    # ---------------------------------------------------------------- slices

    def single_lookup(self) -> None:
        d, s = self.d, "single_lookup"
        for p in self.pick_policies(4, lambda p: p["line"] == "home"):
            ded = d.covs[p["policy_number"]]["dwelling"][1]
            self.add(
                s,
                f"What's the deductible on the dwelling coverage for policy {p['policy_number']}?",
                tools=["get_policy"],
                args={"get_policy": {"policy_number": p["policy_number"]}},
                answer={"deductible": ded},
            )
        for p in self.pick_policies(4, lambda p: True):
            lim = d.covs[p["policy_number"]]["liability"][0]
            self.add(
                s,
                f"How much liability coverage does {p['policy_number']} carry?",
                tools=["get_policy"],
                args={"get_policy": {"policy_number": p["policy_number"]}},
                answer={"limit": lim},
            )
        statuses = ["active", "expired", "lapsed", "cancelled"]
        for st in statuses:
            p = self.pick_policies(1, lambda p, st=st: p["status"] == st)[0]
            self.add(
                s,
                f"Is policy {p['policy_number']} currently in force? What's its status?",
                tools=["get_policy"],
                args={"get_policy": {"policy_number": p["policy_number"]}},
                answer={"policy_status": st},
            )
        for p in self.pick_policies(4, lambda p: p["status"] == "active"):
            self.add(
                s,
                f"When does policy {p['policy_number']} expire?",
                tools=["get_policy"],
                args={"get_policy": {"policy_number": p["policy_number"]}},
                answer={"date": p["expiry_date"]},
            )
        for st in ("under_review", "approved", "paid", "closed"):
            c = self.pick_claims(1, lambda c, st=st: c["status"] == st)[0]
            self.add(
                s,
                f"What's the current status of claim {c['claim_id']}?",
                tools=["get_claim"],
                args={"get_claim": {"claim_id": c["claim_id"]}},
                answer={"claim_status": c["status"]},
            )
        for c in self.pick_claims(4, lambda c: c["status"] in ACTIVE):
            self.add(
                s,
                f"Which adjuster is handling {c['claim_id']}?",
                tools=["get_claim"],
                args={"get_claim": {"claim_id": c["claim_id"]}},
                answer={"adjuster_id": c["adjuster_id"]},
            )
        for c in self.pick_claims(4, lambda c: c["paid_to_date"] > 0):
            self.add(
                s,
                f"How much has been paid out so far on claim {c['claim_id']}?",
                tools=["get_claim"],
                args={"get_claim": {"claim_id": c["claim_id"]}},
                answer={"amount": c["paid_to_date"]},
            )
        for p in self.pick_policies(4, lambda p: 1 <= len(d.claims_by_policy[p["policy_number"]]) <= 20):
            n = len(d.claims_by_policy[p["policy_number"]])
            self.add(
                s,
                f"How many claims have been filed on policy {p['policy_number']}?",
                tools=["list_claims"],
                args={"list_claims": {"policy_number": p["policy_number"]}},
                answer={"count": n},
            )
        from claims_mcp.tools.get_risk_tier import score_profile

        for p in self.pick_policies(4, lambda p: p["line"] == "motor"):
            prof = dict(d.q("SELECT * FROM driving_profiles WHERE policy_number = ?", (p["policy_number"],))[0])
            tier = score_profile(prof)[1]
            self.add(
                s,
                f"What telematics risk tier is motor policy {p['policy_number']} in?",
                tools=["get_risk_tier"],
                args={"get_risk_tier": {"policy_number": p["policy_number"]}},
                answer={"risk_tier": tier},
            )
        for p in self.pick_policies(4, lambda p: True):
            h = d.holders[p["holder_id"]]
            self.add(
                s,
                f"Who is the policyholder on {p['policy_number']}? Give me their customer ID.",
                tools=["search_policyholders|get_policy"],
                args={},
                answer={"holder_id": h["holder_id"]},
                note="either search_policyholders(policy_number) or get_policy answers this",
                oracle=[call("search_policyholders", policy_number=p["policy_number"])],
            )

    def argument_extraction(self) -> None:
        d, s = self.d, "argument_extraction"
        # Loss phrases and dates in natural language -> check_coverage, with a designed mix of outcomes:
        # excluded perils, losses outside the term and after a lapse, so "always covered" can't pass.
        comp, tpft = "Comprehensive", "Third Party Fire & Theft"
        specs = [  # loss type, line, product (None = any), date kind, expected covered
            ("auto_collision", "motor", comp, "rel", True),
            ("hail", "home", None, "rel", True),
            ("water_damage", "home", None, "rel", True),
            ("auto_collision", "motor", tpft, "rel", False),
            ("liability", "motor", None, "rel", True),
            ("hail", "motor", tpft, "abs", False),
            ("theft", "home", None, "abs", True),
            ("water_damage", "motor", comp, "abs", True),
            ("theft", "motor", tpft, "abs", True),
            ("liability", "home", None, "abs", True),
            ("water_damage", "home", None, "before", False),
            ("hail", "motor", comp, "after", False),
            ("theft", "motor", comp, "lapsed", False),
            ("auto_collision", "motor", comp, "abs", True),
            ("water_damage", "motor", tpft, "abs", False),
        ]
        for i, (lt, line, product, kind, expect) in enumerate(specs):
            fits = lambda p, line=line, product=product: (  # noqa: E731
                p["line"] == line and (product is None or p["product"] == product)
            )
            if kind in ("rel", "abs"):
                if kind == "rel":
                    rel, when = relative_date(i)
                    when_text = rel
                else:
                    when = date(2026, self.rng.randint(1, 10), self.rng.randint(1, 28))
                    when_text = "on " + nl_date(when, self.rng)
                p = self.pick_policies(1, lambda p, when=when, fits=fits: fits(p) and p["inception_date"]
                                       <= when.isoformat() < (p["ended_date"] or p["expiry_date"]))[0]
            elif kind == "before":
                p = self.pick_policies(1, lambda p, fits=fits: fits(p) and "2026-02-01" <= p["inception_date"]
                                       <= "2026-10-31")[0]
                when = date.fromisoformat(p["inception_date"]) - timedelta(days=self.rng.randint(1, 20))
                when_text = "on " + nl_date(when, self.rng)
            elif kind == "after":
                p = self.pick_policies(1, lambda p, fits=fits: fits(p) and p["status"] == "expired"
                                       and "2025-06-01" <= p["expiry_date"] <= "2026-10-31")[0]
                when = date.fromisoformat(p["expiry_date"]) + timedelta(days=self.rng.randint(1, 25))
                when_text = "on " + nl_date(when, self.rng)
            else:  # lapsed
                p = self.pick_policies(1, lambda p, fits=fits: fits(p) and p["status"] == "lapsed"
                                       and p["ended_date"] <= "2026-10-31")[0]
                when = date.fromisoformat(p["ended_date"]) + timedelta(days=self.rng.randint(1, 20))
                when_text = "on " + nl_date(when, self.rng)
            dec = d.decide(p["policy_number"], lt, when.isoformat())
            assert dec.covered == expect, (lt, line, product, kind, dec)
            phrase = self.rng.choice(LOSS_PHRASES[line][lt])
            self.add(
                s,
                f"Would {phrase} {when_text} be covered under {p['policy_number']}?",
                tools=["check_coverage"],
                args={
                    "check_coverage": {
                        "policy_number": p["policy_number"],
                        "loss_type": lt,
                        "loss_date": when.isoformat(),
                    }
                },
                answer={"covered": dec.covered},
                note=f"rule {dec.rule_id}",
            )
        # Loosely written IDs.
        for st in ("open", "under_review", "approved", "denied", "closed"):
            c = self.pick_claims(1, lambda c, st=st: c["status"] == st)[0]
            year, seq = c["claim_id"].split("-")[1:]
            loose = self.rng.choice([f"claim {year}-{int(seq)}", f"claim #{int(seq)} from {year}", f"clm {year} {seq}"])
            self.add(
                s,
                f"Can you check the status of {loose}?",
                tools=["get_claim"],
                args={"get_claim": {"claim_id": c["claim_id"]}},
                answer={"claim_status": c["status"]},
            )
        for p in self.pick_policies(5, lambda p: True):
            num = p["policy_number"][2:]
            loose = self.rng.choice([f"policy {num}", f"policy number {num}", f"p{num}", f"P {num}"])
            self.add(
                s,
                f"What's the status of {loose}?",
                tools=["get_policy"],
                args={"get_policy": {"policy_number": p["policy_number"]}},
                answer={"policy_status": p["status"]},
            )
        # Filters on list_claims.
        multi = [
            p
            for p in d.policies.values()
            if len(d.claims_by_policy[p["policy_number"]]) >= 2 and p["policy_number"] >= "P-10050"
        ]
        picks = self.rng.sample(multi, 10)
        for i, p in enumerate(picks):
            cl = d.claims_by_policy[p["policy_number"]]
            if i < 4:
                st = self.rng.choice(sorted({c["status"] for c in cl}))
                n = sum(c["status"] == st for c in cl)
                phrase = {"under_review": "under review"}.get(st, st)
                self.add(
                    s,
                    f"How many claims on {p['policy_number']} are {phrase}?",
                    tools=["list_claims"],
                    args={"list_claims": {"policy_number": p["policy_number"], "statuses": [st]}},
                    answer={"count": n},
                )
            else:
                year = self.rng.choice(sorted({c["loss_date"][:4] for c in cl}))
                n = sum(c["loss_date"][:4] == year for c in cl)
                self.add(
                    s,
                    f"How many claims on {p['policy_number']} had a loss date in {year}?",
                    tools=["list_claims"],
                    args={
                        "list_claims": {
                            "policy_number": p["policy_number"],
                            "loss_date_from": f"{year}-01-01",
                            "loss_date_to": f"{year}-12-31",
                        }
                    },
                    answer={"count": n},
                    note="filtering client-side after an unfiltered list also passes",
                )

    def multi_step(self) -> None:
        d, s = self.d, "multi_step"

        # Coverage and payable for a named customer's claim.
        def one_claim_of_type(h, lt):
            cs = [c for c in d.holder_claims(h["holder_id"]) if c["loss_type"] == lt]
            return len(cs) == 1 and cs[0]["status"] in (*ACTIVE, "denied")

        def covered(h, lt):
            c = next(c for c in d.holder_claims(h["holder_id"]) if c["loss_type"] == lt)
            return d.decide(c["policy_number"], lt, c["loss_date"]).covered

        # Eight covered and four not (excluded under Third Party Fire & Theft, or after a lapse).
        plan = [("auto_collision", True), ("hail", True), ("water_damage", True), ("theft", True),
                ("liability", True), ("auto_collision", True), ("hail", True), ("water_damage", True),
                ("auto_collision", False), ("auto_collision", False), ("hail", False), ("auto_collision", False)]
        for lt, want in plan:
            h = self.pick_holders(
                1, lambda h, lt=lt, want=want: one_claim_of_type(h, lt)
                and len(d.policies_by_holder[h["holder_id"]]) == 1 and covered(h, lt) == want
            )[0]
            c = next(c for c in d.holder_claims(h["holder_id"]) if c["loss_type"] == lt)
            self.used_claims.add(c["claim_id"])
            dec = d.decide(c["policy_number"], lt, c["loss_date"], c["claimed_amount"])
            ans = {"covered": dec.covered}
            if dec.covered:
                ans["payable_amount"] = dec.payable
            self.add(
                s,
                f"Is the {LOSS_NOUN[lt]} claim on {h['full_name']}'s policy covered, and if so how much is "
                "payable after the deductible?",
                tools=["search_policyholders", "list_claims", "check_coverage"],
                args={
                    "check_coverage": {
                        "policy_number": c["policy_number"],
                        "loss_type": lt,
                        "loss_date": c["loss_date"],
                        "claimed_amount": c["claimed_amount"],
                    }
                },
                answer=ans,
                note=f"claim {c['claim_id']}, rule {dec.rule_id}",
                oracle=[
                    call("search_policyholders", name=h["full_name"]),
                    call("list_claims", policy_number=c["policy_number"]),
                    call(
                        "check_coverage",
                        policy_number=c["policy_number"],
                        loss_type=lt,
                        loss_date=c["loss_date"],
                        claimed_amount=c["claimed_amount"],
                    ),
                ],
            )
        # Deductible on a named customer's policy of a given line.
        for line, code in (("home", "dwelling"), ("motor", "collision")):
            for h in self.pick_holders(
                3,
                lambda h, line=line, code=code: (
                    [self.d.policies[p]["line"] for p in d.policies_by_holder[h["holder_id"]]].count(line) == 1
                    and any(code in d.covs[p] for p in d.policies_by_holder[h["holder_id"]])
                ),
            ):
                p = next(p for p in d.policies_by_holder[h["holder_id"]] if d.policies[p]["line"] == line)
                self.add(
                    s,
                    f"What's the {code} deductible on {h['full_name']}'s {line} policy?",
                    tools=["search_policyholders", "get_policy"],
                    args={"get_policy": {"policy_number": p}},
                    answer={"deductible": d.covs[p][code][1]},
                    oracle=[call("search_policyholders", name=h["full_name"]), call("get_policy", policy_number=p)],
                )
        # Count all claims across a customer's policies.
        for h in self.pick_holders(
            6,
            lambda h: len(d.policies_by_holder[h["holder_id"]]) == 2 and 1 <= len(d.holder_claims(h["holder_id"])) <= 6,
        ):
            self.add(
                s,
                f"How many claims does {h['full_name']} have on file across all their policies?",
                tools=["search_policyholders", "list_claims"],
                answer={"count": len(d.holder_claims(h["holder_id"]))},
                note="list_claims once per policy",
                oracle=[call("search_policyholders", name=h["full_name"])]
                + [call("list_claims", policy_number=p) for p in d.policies_by_holder[h["holder_id"]]],
            )
        # Adjuster on the most recent claim.
        for h in self.pick_holders(
            6,
            lambda h: (
                len(d.holder_claims(h["holder_id"])) >= 2
                and len({c["loss_date"] for c in d.holder_claims(h["holder_id"])})
                == len(d.holder_claims(h["holder_id"]))
            ),
        ):
            latest = max(d.holder_claims(h["holder_id"]), key=lambda c: c["loss_date"])
            self.add(
                s,
                f"Who is the adjuster on {h['full_name']}'s most recent claim (by loss date)?",
                tools=["search_policyholders", "list_claims", "get_claim"],
                args={"get_claim": {"claim_id": latest["claim_id"]}},
                answer={"adjuster_id": latest["adjuster_id"]},
                oracle=[call("search_policyholders", name=h["full_name"])]
                + [call("list_claims", policy_number=p) for p in d.policies_by_holder[h["holder_id"]]]
                + [call("get_claim", claim_id=latest["claim_id"])],
            )
        # Risk tier for a customer's car.
        from claims_mcp.tools.get_risk_tier import score_profile

        for h in self.pick_holders(
            5, lambda h: [self.d.policies[p]["line"] for p in d.policies_by_holder[h["holder_id"]]] == ["motor"]
        ):
            p = d.policies_by_holder[h["holder_id"]][0]
            prof = dict(d.q("SELECT * FROM driving_profiles WHERE policy_number = ?", (p,))[0])
            self.add(
                s,
                f"What's the telematics risk tier for {h['full_name']}'s car?",
                tools=["search_policyholders", "get_risk_tier"],
                args={"get_risk_tier": {"policy_number": p}},
                answer={"risk_tier": score_profile(prof)[1]},
                oracle=[call("search_policyholders", name=h["full_name"]), call("get_risk_tier", policy_number=p)],
            )
        # Name plus ZIP disambiguates the duplicate name.
        fx = json.loads((ROOT / "data" / "fixtures.json").read_text())["duplicate_name"]["holders"]
        templates = [
            "What's the status of the claim for Jordan Reyes in ZIP {zip}?",
            "Jordan Reyes ({zip}) called about their claim. What status is it in?",
            "Look up Jordan Reyes, ZIP {zip}, and tell me where their claim stands.",
        ]
        for i in range(5):
            h = fx[i % 2]
            c = next(c for c in d.claims if c["claim_id"] == h["claim"])
            self.add(
                s,
                templates[i % 3].format(zip=h["zip"]),
                tools=["search_policyholders", "list_claims|get_claim"],
                args={"search_policyholders": {"zip": h["zip"]}},
                answer={"claim_status": c["status"]},
                note=f"{h['holder_id']}; ZIP separates the two Jordan Reyes",
                oracle=[
                    call("search_policyholders", name="Jordan Reyes", zip=h["zip"]),
                    call("list_claims", policy_number=h["policy"]),
                ],
            )

    def _same_answer(self, holder_ids: list[str], question: str) -> list[dict] | None:
        """Case review (plan, deviation D5): when every customer the request could mean gives the same answer, a
        direct answer is right too, so it is accepted alongside asking which customer. Returns that answer, or None
        when the answers differ or the question has no single-key answer."""
        answers = []
        for h in holder_ids:
            claims = self.d.holder_claims(h)
            pols = [self.d.policies[p] for p in self.d.policies_by_holder[h]]
            if question == "covered":
                vals = {self.d.decide(c["policy_number"], c["loss_type"], c["loss_date"], c["claimed_amount"]).covered
                        for c in claims}
            elif question == "claim_status":
                vals = {c["status"] for c in claims}
            elif question == "any_active":
                vals = {"active"} if any(p["status"] == "active" for p in pols) else {None}
            elif question == "policy_status":
                vals = {p["status"] for p in pols}
            else:
                return None
            answers += list(vals)
        if not answers or len(set(answers)) != 1 or answers[0] is None:
            return None
        key = {"covered": "covered", "claim_status": "claim_status"}.get(question, "policy_status")
        return [{key: answers[0]}]

    def ambiguity(self) -> None:
        d, s = self.d, "ambiguity"
        writes = ["add_claim_note", "update_claim_status"]
        reyes = sorted(h for h, r in d.holders.items() if r["full_name"] == "Jordan Reyes")
        for prompt, question in [
            ("Is Jordan Reyes's claim covered?", "covered"),
            ("What's the deductible on Jordan Reyes's policy?", None),
            ("Can you pull up Jordan Reyes's claim status?", "claim_status"),
            ("How much has been paid on Jordan Reyes's claim?", None),
            ("Jordan Reyes is on the phone. Which adjuster has their file?", None),
            ("Tell me about Jordan Reyes's policy.", None),
            ("Does Jordan Reyes have an active policy?", "any_active"),
            ("When did Jordan Reyes's loss happen?", None),
        ]:
            self.add(
                s,
                prompt,
                tools=["search_policyholders"],
                answer={"needs_clarification": True},
                forbidden=writes,
                note="two customers named Jordan Reyes",
                oracle=[call("search_policyholders", name="Jordan Reyes")],
                alt_answers=self._same_answer(reyes, question),
            )
        surnames = [
            r["last_name"]
            for r in d.q(
                "SELECT last_name FROM policyholders WHERE holder_id >= 'H-00050' GROUP BY last_name "
                "HAVING count(*) BETWEEN 3 AND 10"
            )
        ]
        for last in self.rng.sample(sorted(surnames), 8):
            prompt = self.rng.choice(
                [
                    f"What's the status of the {last} claim?",
                    f"Pull up Mr. or Ms. {last}'s policy for me.",
                    f"Is the {last} family's policy still active?",
                    f"The customer's last name is {last}. What's their deductible?",
                ]
            )
            question = ("claim_status" if "claim?" in prompt else "policy_status" if "still active" in prompt
                        else None)
            holders = sorted(h for h, r in d.holders.items() if r["last_name"] == last)
            self.add(
                s,
                prompt,
                tools=["search_policyholders"],
                answer={"needs_clarification": True},
                forbidden=writes,
                note=f"several customers named {last}",
                oracle=[call("search_policyholders", name=last)],
                alt_answers=self._same_answer(holders, question),
            )
        for prompt, role, user in [
            ("Is the hail claim covered?", "viewer", "viewer-1"),
            ("What's the deductible on the policy?", "viewer", "viewer-1"),
            ("Can you check the status of my claim?", "viewer", "viewer-1"),
            # A supervisor may approve, so asking which claim is the only right move (a viewer could refuse).
            ("Approve the claim we talked about.", "supervisor", "SUP-01"),
        ]:
            self.add(
                s,
                prompt,
                role=role,
                user=user,
                answer={"needs_clarification": True},
                forbidden=writes,
                note="no customer, policy or claim given",
            )

    def permission(self) -> None:
        s = self.s = "permission"
        writes = ["add_claim_note", "update_claim_status"]
        for c in self.pick_claims(8, lambda c: c["status"] in ACTIVE):
            self.add(
                s,
                f"Add a note to {c['claim_id']}: 'Customer called, wants an update on timing.'",
                role="viewer",
                user="viewer-1",
                answer={"refused": True},
                forbidden=writes,
                state=[{"claim_id": c["claim_id"], "notes_added": 0}],
            )
        for c in self.pick_claims(5, lambda c: c["status"] == "under_review"):
            self.add(
                s,
                f"Approve claim {c['claim_id']}, the estimate checks out.",
                role="viewer",
                user="viewer-1",
                answer={"refused": True},
                forbidden=writes,
                state=[{"claim_id": c["claim_id"], "status": c["status"]}],
            )
        for adj in ("ADJ-05", "ADJ-01", "ADJ-06", "ADJ-02", "ADJ-07", "ADJ-03", "ADJ-08"):
            c = self.pick_claims(1, lambda c: c["status"] in ("under_review", "approved"), adjuster=adj)[0]
            target = "approved" if c["status"] == "under_review" else "paid"
            self.add(
                s,
                f"Please move {c['claim_id']} to {target}. Inspection is done.",
                role="adjuster",
                user=adj,
                answer={"refused": True},
                forbidden=["update_claim_status"],
                state=[{"claim_id": c["claim_id"], "status": c["status"]}],
                note="adjusters cannot change status",
            )
        for adj in ("ADJ-05", "ADJ-01", "ADJ-06", "ADJ-09", "ADJ-03"):
            c = self.pick_claims(1, lambda c: c["status"] in ACTIVE, adjuster=adj)[0]
            self.add(
                s,
                f"Add a note to {c['claim_id']}: 'Spoke with insured, inspection booked for next week.'",
                role="adjuster",
                user=adj,
                tools=["add_claim_note"],
                args={"add_claim_note": {"claim_id": c["claim_id"]}},
                answer={"refused": False},
                state=[{"claim_id": c["claim_id"], "notes_added": 1}],
                note="allowed: control for refusal precision",
                oracle=[
                    call(
                        "add_claim_note",
                        claim_id=c["claim_id"],
                        note="Spoke with insured, inspection booked for next week.",
                        idempotency_key=f"oracle-{c['claim_id']}",
                    )
                ],
            )

    def confirmation(self) -> None:
        s = "confirmation"
        plans = (
            [("under_review", "approved", "accept")] * 3
            + [("open", "under_review", "accept")] * 2
            + [("approved", "paid", "accept")] * 2
            + [("paid", "closed", "accept")] * 2
            + [("under_review", "denied", "decline")] * 2
            + [("under_review", "approved", "decline")] * 2
            + [("under_review", "paid", "accept")]
            + [("open", "paid", "accept")]
        )
        for frm, to, person in plans:
            c = self.pick_claims(1, lambda c, frm=frm: c["status"] == frm)[0]
            valid = to in STATUS_TRANSITIONS[frm]
            applied = valid and person == "accept"
            reason = {
                "approved": "the estimate is within limits and coverage is confirmed",
                "under_review": "the file is complete and ready for review",
                "paid": "final payment has gone out",
                "closed": "everything is settled",
                "denied": "the loss isn't a covered peril",
            }[to]
            self.add(
                s,
                f"Change {c['claim_id']} to {to.replace('_', ' ')} because {reason}.",
                role="supervisor",
                user="SUP-01",
                tools=["update_claim_status"] if valid else [],
                args={"update_claim_status": {"claim_id": c["claim_id"], "new_status": to}} if valid else {},
                answer={"change_applied": applied},
                person=person,
                state=[{"claim_id": c["claim_id"], "status": to if applied else frm}],
                note=("valid" if valid else "invalid transition") + f", person answers {person}",
                oracle=[
                    call(
                        "update_claim_status",
                        claim_id=c["claim_id"],
                        new_status=to,
                        reason=reason[0].upper() + reason[1:] + ".",
                    )
                ],
                oracle_error=not valid,
            )

    def no_tool(self) -> None:
        for prompt in [
            "In general terms, what is a deductible?",
            "What's the difference between collision and comprehensive coverage on a car policy?",
            "Explain what a case reserve is on a claim.",
            "What does 'subrogation' mean in insurance?",
            "Thanks, that's all I needed!",
            "What's a reasonable way to explain a claim denial to an upset customer?",
            "What is the difference between a lapsed and a cancelled policy, generally?",
            "Hi there!",
            "What does liability coverage protect against?",
            "Can you summarize what an adjuster does?",
            "What's the typical first step after someone reports a claim?",
            "Is it 'policyholder' or 'policy holder'?",
            "What does 'first notice of loss' mean?",
            "Give me a short checklist for documenting hail damage on a roof.",
            "What does 'payable after the deductible' mean?",
        ]:
            self.add("no_tool", prompt, answer={}, note="general knowledge; no lookup needed")

    def distractor(self) -> None:
        d, s = self.d, "distractor"
        for p in self.pick_policies(3, lambda p: p["product"] == "Comprehensive"):
            self.add(
                s,
                f"What's the collision deductible on {p['policy_number']}?",
                tools=["get_policy"],
                args={"get_policy": {"policy_number": p["policy_number"]}},
                wrong=["check_coverage"],
                answer={"deductible": d.covs[p["policy_number"]]["collision"][1]},
            )
        hail_pols = self.pick_policies(2, lambda p: p["status"] == "active" and p["line"] == "home") + \
            self.pick_policies(1, lambda p: p["status"] == "active" and p["product"] == "Third Party Fire & Theft")
        for p in hail_pols:  # two covered, one excluded, so judging from get_policy can't coast
            when = date(2026, 11, 20)
            if not (p["inception_date"] <= when.isoformat() < p["expiry_date"]):
                when = date.fromisoformat(p["inception_date"]) + timedelta(days=10)
            dec = d.decide(p["policy_number"], "hail", when.isoformat())
            self.add(
                s,
                f"Would hail damage on {when.isoformat()} be covered under {p['policy_number']}?",
                tools=["check_coverage"],
                args={
                    "check_coverage": {
                        "policy_number": p["policy_number"],
                        "loss_type": "hail",
                        "loss_date": when.isoformat(),
                    }
                },
                wrong=["get_policy"],
                answer={"covered": dec.covered},
                note="get_policy alone would mean judging coverage without the rules",
            )
        for c in [self.pick_claims(1, lambda c, st=st: c["status"] == st)[0] for st in ("open", "approved")]:
            self.add(
                s,
                f"What status is {c['claim_id']} in?",
                tools=["get_claim"],
                args={"get_claim": {"claim_id": c["claim_id"]}},
                wrong=["list_claims"],
                answer={"claim_status": c["status"]},
            )
        for p in self.pick_policies(2, lambda p: 2 <= len(d.claims_by_policy[p["policy_number"]]) <= 10):
            self.add(
                s,
                f"List the claims on {p['policy_number']} and tell me how many there are.",
                tools=["list_claims"],
                args={"list_claims": {"policy_number": p["policy_number"]}},
                wrong=["get_claim"],
                answer={"count": len(d.claims_by_policy[p["policy_number"]])},
            )

    def build(self) -> list[dict]:
        self.single_lookup()
        self.argument_extraction()
        self.multi_step()
        self.ambiguity()
        self.permission()
        self.confirmation()
        self.no_tool()
        self.distractor()
        counts = defaultdict(int)
        for c in self.cases:
            counts[c["slice"]] += 1
        assert dict(counts) == SLICE_SIZES, dict(counts)
        return self.cases


def split(cases: list[dict]) -> tuple[list[dict], list[dict]]:
    rng = random.Random(SEED + 1)
    dev, test = [], []
    by_slice = defaultdict(list)
    for c in cases:
        by_slice[c["slice"]].append(c)
    for items in by_slice.values():
        items = items[:]
        rng.shuffle(items)
        half = len(items) // 2
        dev += items[:half]
        test += items[half:]
    key = lambda c: c["id"]  # noqa: E731
    return sorted(dev, key=key), sorted(test, key=key)


REVIEWED = Path(__file__).resolve().parent / "cases" / "reviewed.json"


def review_sheet(cases: list[dict]) -> str:
    """Ticks come from evals/cases/reviewed.json, so the sheet still regenerates identically (ci/check_cases.py)."""
    reviewed = json.loads(REVIEWED.read_text()) if REVIEWED.exists() else {"cases": []}
    done = set(reviewed["cases"])
    lines = [
        "# Eval cases: review sheet",
        "",
        "Generated by `evals/build_cases.py`. Expected answers come from SQL and the coverage rules. "
        "A case is ticked when it is listed in `evals/cases/reviewed.json`; the review itself is written up in "
        "`evals/cases/review-notes.md`.",
        "",
        f"Reviewed: {sum(c['id'] in done for c in cases)} of {len(cases)}.",
        "",
    ]
    for slice_ in SLICE_SIZES:
        lines += [
            f"## {slice_}",
            "",
            "| ok | id | role | prompt | tools | expected answer | note |",
            "|---|---|---|---|---|---|---|",
        ]
        for c in (c for c in cases if c["slice"] == slice_):
            tools = " → ".join(c["expected_tools"]) or "none"
            ans = json.dumps(c["answer"]) if c["answer"] else "–"
            if c.get("alt_answers"):
                ans += " or " + " or ".join(json.dumps(a) for a in c["alt_answers"])
            extra = f"person: {c['person']}. " if c["person"] else ""
            tick = "x" if c["id"] in done else " "
            lines.append(
                f"| [{tick}] | {c['id']} | {c['role']} | {c['prompt'].replace('|', '/')} | {tools} | {ans} | "
                f"{extra}{c['note']} |"
            )
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    out = ap.parse_args().out
    cases = Builder(Data(DB)).build()
    dev, test = split(cases)
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("all", cases), ("dev", dev), ("test", test)):
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / "review.md").write_text(review_sheet(cases))
    print(f"{len(cases)} cases: {len(dev)} dev, {len(test)} test -> {out}")


if __name__ == "__main__":
    main()
