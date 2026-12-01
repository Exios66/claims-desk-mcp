"""Telematics risk tier for a motor policy.

Until the telematics model exists this serves a transparent stub: a logistic
score over standardized driving-profile features with fixed weights. The
response says so (model_version "stub-0", is_stub true). Swapping in the real
model means replacing ``score_profile``; the tool's contract stays the same.
"""

from __future__ import annotations

import math

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from claims_mcp.db.store import NotFound
from claims_mcp.tools.common import READ_ONLY, Deps, PolicyNumber, pick

FULL = (
    "Get the telematics risk score (0-100, higher is riskier) and tier (low, medium, high, very_high) for a "
    "motor policy, with the top factors behind it, from the policy's observed driving profile. Only motor "
    "policies have one. The score is for underwriting and claims triage context; it does not change "
    "coverage, so use check_coverage for coverage questions. While is_stub is true the score comes from a "
    "placeholder model and should be described that way. Example: {\"policy_number\": \"P-10422\"}."
)
TERSE = "Get the telematics risk score and tier for a motor policy."

MODEL_VERSION = "stub-0"
# feature: (reference mean, reference sd, weight). Weights are illustrative, not fitted.
FEATURES: dict[str, tuple[float, float, float]] = {
    "harsh_brakes_per_100mi": (1.3, 1.0, 0.55),
    "rapid_accels_per_100mi": (1.1, 0.8, 0.35),
    "pct_time_speeding": (6.0, 4.5, 0.50),
    "phone_use_min_per_hr": (1.1, 1.0, 0.45),
    "pct_night_driving": (11.0, 7.0, 0.30),
    "annual_miles": (9500.0, 5000.0, 0.20),
}
TIERS = ((35, "low"), (55, "medium"), (75, "high"), (101, "very_high"))


class Factor(BaseModel):
    feature: str
    value: float
    effect: str = Field(description="'raises risk' or 'lowers risk'")
    contribution: float = Field(description="Points on the logit scale")


class RiskTier(BaseModel):
    policy_number: str
    score: int = Field(ge=0, le=100)
    tier: str
    top_factors: list[Factor]
    observed_days: int
    model_version: str
    is_stub: bool


def score_profile(profile: dict) -> tuple[int, str, list[Factor]]:
    contributions = []
    for name, (mean, sd, w) in FEATURES.items():
        z = (float(profile[name]) - mean) / sd
        contributions.append((name, float(profile[name]), w * z))
    logit = sum(c for _, _, c in contributions) - 0.4
    score = round(100 / (1 + math.exp(-logit)))
    tier = next(label for bound, label in TIERS if score < bound)
    top = sorted(contributions, key=lambda c: abs(c[2]), reverse=True)[:3]
    factors = [Factor(feature=n, value=v, effect="raises risk" if c > 0 else "lowers risk",
                      contribution=round(c, 3)) for n, v, c in top]
    return score, tier, factors


def register(mcp: MCPServer, deps: Deps) -> None:
    @mcp.tool(name="get_risk_tier", title="Get risk tier", description=pick(deps.settings.descriptions, FULL, TERSE),
              annotations=READ_ONLY)
    def get_risk_tier(policy_number: PolicyNumber) -> RiskTier:
        try:
            p = deps.store.policy(policy_number)
        except NotFound as e:
            raise ToolError(str(e)) from None
        if p["line"] != "motor":
            raise ToolError(f"Policy {policy_number} is a {p['line']} policy; risk tiers exist only for motor "
                            "policies.")
        profile = deps.store.driving_profile(policy_number)
        if profile is None:
            raise ToolError(f"No driving profile on file for {policy_number}.")
        score, tier, factors = score_profile(profile)
        return RiskTier(policy_number=policy_number, score=score, tier=tier, top_factors=factors,
                        observed_days=profile["observed_days"], model_version=MODEL_VERSION, is_stub=True)
