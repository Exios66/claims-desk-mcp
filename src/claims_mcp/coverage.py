"""Deterministic coverage rules.

check_coverage never asks the model whether something is covered: it runs the
rules below, in priority order, and the first match decides. The same rules are
written to the ``coverage_rules`` table at build time and used by the data
build to decide which synthetic claims were denied, so the data and the tool
always agree.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

LossType = Literal["auto_collision", "hail", "water_damage", "theft", "liability"]
LOSS_TYPES: tuple[str, ...] = ("auto_collision", "hail", "water_damage", "theft", "liability")

CLAIM_STATUSES: tuple[str, ...] = ("open", "under_review", "approved", "denied", "paid", "closed")

# Allowed status moves for update_claim_status. Anything else is refused.
STATUS_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "open": ("under_review", "denied", "closed"),
    "under_review": ("approved", "denied", "open"),
    "approved": ("paid", "under_review"),
    "denied": ("closed", "under_review"),
    "paid": ("closed",),
    "closed": ("open",),  # reopen
}


@dataclass(frozen=True)
class Rule:
    rule_id: str
    priority: int
    kind: Literal["term", "status", "product"]
    outcome: Literal["covered", "not_covered"]
    description: str
    line: str | None = None
    product: str | None = None
    loss_type: str | None = None
    coverage_code: str | None = None


COMP = "Comprehensive"
TPFT = "Third Party Fire & Theft"
HOME = "Homeowners"

RULES: tuple[Rule, ...] = (
    # Term and status rules run first.
    Rule("R-TERM-BEFORE", 10, "term", "not_covered",
         "Loss date is before the policy's inception date."),
    Rule("R-TERM-AFTER", 11, "term", "not_covered",
         "Loss date is on or after the policy's expiry date."),
    Rule("R-STATUS-LAPSED", 20, "status", "not_covered",
         "Policy lapsed for non-payment before the loss date."),
    Rule("R-STATUS-CANCELLED", 21, "status", "not_covered",
         "Policy was cancelled before the loss date."),
    # Motor, Comprehensive.
    Rule("R-MC-COLLISION", 100, "product", "covered", "Collision damage to the insured vehicle.",
         "motor", COMP, "auto_collision", "collision"),
    Rule("R-MC-HAIL", 101, "product", "covered", "Hail damage falls under comprehensive (other than collision).",
         "motor", COMP, "hail", "comprehensive"),
    Rule("R-MC-WATER", 102, "product", "covered", "Flood or water damage to the vehicle falls under comprehensive.",
         "motor", COMP, "water_damage", "comprehensive"),
    Rule("R-MC-THEFT", 103, "product", "covered", "Theft of or from the vehicle falls under comprehensive.",
         "motor", COMP, "theft", "comprehensive"),
    Rule("R-MC-LIABILITY", 104, "product", "covered", "Third-party injury or property damage.",
         "motor", COMP, "liability", "liability"),
    # Motor, Third Party Fire & Theft.
    Rule("R-MT-COLLISION-EXCL", 110, "product", "not_covered",
         "Third Party Fire & Theft does not cover damage to the insured's own vehicle from a collision.",
         "motor", TPFT, "auto_collision"),
    Rule("R-MT-HAIL-EXCL", 111, "product", "not_covered",
         "Third Party Fire & Theft does not cover weather damage such as hail.",
         "motor", TPFT, "hail"),
    Rule("R-MT-WATER-EXCL", 112, "product", "not_covered",
         "Third Party Fire & Theft does not cover flood or water damage.",
         "motor", TPFT, "water_damage"),
    Rule("R-MT-THEFT", 113, "product", "covered", "Theft of the vehicle is covered under fire and theft.",
         "motor", TPFT, "theft", "fire_theft"),
    Rule("R-MT-LIABILITY", 114, "product", "covered", "Third-party injury or property damage.",
         "motor", TPFT, "liability", "liability"),
    # Home.
    Rule("R-H-COLLISION-NA", 200, "product", "not_covered",
         "Vehicle collision is not a home policy peril; it belongs on a motor policy.",
         "home", HOME, "auto_collision"),
    Rule("R-H-HAIL", 201, "product", "covered", "Hail damage to the dwelling.",
         "home", HOME, "hail", "dwelling"),
    Rule("R-H-WATER", 202, "product", "covered", "Sudden escape of water damaging the dwelling.",
         "home", HOME, "water_damage", "dwelling"),
    Rule("R-H-THEFT", 203, "product", "covered", "Theft of contents from the home.",
         "home", HOME, "theft", "contents"),
    Rule("R-H-LIABILITY", 204, "product", "covered", "Personal liability for injury or damage to others.",
         "home", HOME, "liability", "liability"),
)

RULES_BY_ID = {r.rule_id: r for r in RULES}


@dataclass(frozen=True)
class Decision:
    covered: bool
    rule_id: str
    reason: str
    coverage_code: str | None = None
    deductible: int | None = None
    limit: int | None = None
    payable: float | None = None  # only when a claimed amount was given


def _d(value: str | date) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)


def evaluate(
    policy: Mapping[str, object],
    coverages: Mapping[str, tuple[int, int]],
    loss_type: str,
    loss_date: str | date,
    amount: float | None = None,
    rules: Sequence[Rule] = RULES,
) -> Decision:
    """Decide whether a loss is covered.

    ``policy`` needs line, product, status, inception_date, expiry_date and
    ended_date. ``coverages`` maps coverage_code to (limit, deductible).
    Coverage runs from inception (inclusive) to expiry or ended_date (exclusive).
    """
    if loss_type not in LOSS_TYPES:
        raise ValueError(f"unknown loss type {loss_type!r}")
    when = _d(loss_date)
    by_id = {r.rule_id: r for r in rules}

    def deny(rule_id: str) -> Decision:
        return Decision(False, rule_id, by_id[rule_id].description)

    if when < _d(policy["inception_date"]):  # type: ignore[arg-type]
        return deny("R-TERM-BEFORE")
    if when >= _d(policy["expiry_date"]):  # type: ignore[arg-type]
        return deny("R-TERM-AFTER")
    ended = policy.get("ended_date")
    if ended and when >= _d(ended):  # type: ignore[arg-type]
        return deny("R-STATUS-LAPSED" if policy["status"] == "lapsed" else "R-STATUS-CANCELLED")

    for rule in sorted((r for r in rules if r.kind == "product"), key=lambda r: r.priority):
        if (rule.line in (None, policy["line"]) and rule.product in (None, policy["product"])
                and rule.loss_type in (None, loss_type)):
            if rule.outcome == "not_covered":
                return Decision(False, rule.rule_id, rule.description)
            assert rule.coverage_code is not None
            if rule.coverage_code not in coverages:
                # A product rule points at a coverage the policy does not carry.
                return Decision(False, rule.rule_id, f"Policy has no {rule.coverage_code} coverage.")
            limit, deductible = coverages[rule.coverage_code]
            payable = None
            if amount is not None:
                payable = round(min(max(amount - deductible, 0.0), float(limit)), 2)
            return Decision(True, rule.rule_id, rule.description, rule.coverage_code, deductible, limit, payable)

    raise LookupError(f"no rule matches line={policy['line']!r} product={policy['product']!r} loss={loss_type!r}")
