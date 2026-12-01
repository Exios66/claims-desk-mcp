"""Seventeen decoy tools for the toolbox-size experiment (8 real tools vs 25).

Enabled only with CLAIMS_DECOYS=1 (or Settings.decoys). They are plausible claims-desk tools, all
read-only, that return deterministic synthetic data derived from their inputs. None of them can
answer an eval question: they cover billing, documents, weather, repair networks and the like, and
some sit deliberately close to a real tool (weather events next to a hail claim, endorsements next
to coverage, a phone lookup next to search) so that picking the right tool takes reading. Calling one
is harmless; the eval counts it against tool selection.
"""

from __future__ import annotations

import hashlib
from datetime import date, timedelta
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from claims_mcp.tools.common import READ_ONLY, ClaimId, Deps, IsoDate, LossType, PolicyNumber

Zip = Annotated[str, Field(pattern=r"^\d{5}$", description="Five-digit ZIP code.")]
AdjusterId = Annotated[str, Field(pattern=r"^(ADJ|SUP)-\d{2}$", description="Adjuster ID, e.g. ADJ-05.")]
HolderId = Annotated[str, Field(pattern=r"^H-\d{5}$", description="Customer ID, e.g. H-00042.")]

DECOY_NAMES = (
    "get_billing_status", "get_premium_history", "calculate_premium_quote", "list_repair_shops",
    "get_weather_events", "get_fraud_indicators", "get_policy_documents", "get_agent_of_record",
    "list_open_tasks", "get_customer_preferences", "estimate_repair_cost", "get_catastrophe_codes",
    "get_regulatory_deadlines", "get_subrogation_status", "get_vehicle_recalls", "lookup_customer_by_phone",
    "get_policy_endorsements",
)


def _n(*parts: Any, mod: int = 1000) -> int:
    """A stable pseudo-random number from the inputs."""
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:8], 16) % mod


def register(mcp: MCPServer, deps: Deps) -> None:
    def tool(description: str):
        return mcp.tool(description=description, annotations=READ_ONLY)

    @tool("Premium billing status for a policy: next due date, amount due in USD and whether autopay is on. "
          "Billing only; says nothing about claims or coverage. Example: {\"policy_number\": \"P-10422\"}.")
    def get_billing_status(policy_number: PolicyNumber) -> dict[str, Any]:
        return {"policy_number": policy_number, "next_due_date": (date(2026, 12, 1) + timedelta(days=_n(policy_number,
                mod=28))).isoformat(), "amount_due": 40 + _n(policy_number, "amt", mod=160), "autopay": _n(
                policy_number, "ap", mod=2) == 1, "past_due": False}

    @tool("Annual premium charged for each term of a policy, in USD. Example: {\"policy_number\": \"P-10422\"}.")
    def get_premium_history(policy_number: PolicyNumber) -> dict[str, Any]:
        base = 600 + _n(policy_number, mod=1400)
        return {"policy_number": policy_number,
                "terms": [{"year": 2024 + i, "annual_premium": base + 35 * i} for i in range(3)]}

    @tool("Indicative premium quote for a new policy from basic rating factors. Quotes only; not for existing "
          "policies or claims. Example: {\"line\": \"motor\", \"zip\": \"55802\", \"insured_value\": 18000}.")
    def calculate_premium_quote(line: Annotated[str, Field(pattern="^(motor|home)$")], zip: Zip,
                                insured_value: Annotated[int, Field(ge=1000, le=5_000_000)]) -> dict[str, Any]:
        rate = 0.045 if line == "motor" else 0.0035
        return {"line": line, "zip": zip, "annual_premium_estimate": round(insured_value * rate + _n(zip, mod=200)),
                "valid_for_days": 30}

    @tool("Repair shops and contractors in the insurer's preferred network near a ZIP code, optionally by "
          "specialty (auto_body, glass, roofing, water_mitigation). Example: {\"zip\": \"55802\", "
          "\"specialty\": \"roofing\"}.")
    def list_repair_shops(zip: Zip, specialty: Annotated[str | None, Field(
            pattern="^(auto_body|glass|roofing|water_mitigation)$")] = None) -> dict[str, Any]:
        spec = specialty or "auto_body"
        return {"zip": zip, "specialty": spec, "shops": [
            {"name": f"{['North Shore', 'Lakeview', 'Pinecrest'][i]} {spec.replace('_', ' ').title()}",
             "distance_miles": round(1 + _n(zip, spec, i, mod=150) / 10, 1)} for i in range(3)]}

    @tool("Severe weather reported near a ZIP code on a date (hail, high wind, flooding) from public storm "
          "reports. Describes the weather only; it does not decide coverage. Example: {\"zip\": \"55802\", "
          "\"on_date\": \"2026-10-18\"}.")
    def get_weather_events(zip: Zip, on_date: IsoDate) -> dict[str, Any]:
        kinds = ["none reported", "hail", "high wind", "heavy rain"]
        return {"zip": zip, "date": on_date.isoformat(), "event": kinds[_n(zip, on_date, mod=4)],
                "source": "synthetic storm reports"}

    @tool("Special investigations unit indicators on a claim (for SIU staff). Example: "
          "{\"claim_id\": \"CLM-2026-000123\"}.")
    def get_fraud_indicators(claim_id: ClaimId) -> dict[str, Any]:
        return {"claim_id": claim_id, "indicators": [], "referred_to_siu": False}

    @tool("Documents on file for a policy (declarations page, application, signed forms), with dates. "
          "Example: {\"policy_number\": \"P-10422\"}.")
    def get_policy_documents(policy_number: PolicyNumber) -> dict[str, Any]:
        return {"policy_number": policy_number, "documents": [
            {"type": "declarations_page", "issued": "2026-01-01"}, {"type": "application", "issued": "2025-12-20"}]}

    @tool("The independent agent or agency that sold a policy. Example: {\"policy_number\": \"P-10422\"}.")
    def get_agent_of_record(policy_number: PolicyNumber) -> dict[str, Any]:
        agencies = ["Harbor Point Agency", "Birch Lane Insurance", "Iron Range Insurance Group"]
        return {"policy_number": policy_number, "agency": agencies[_n(policy_number, mod=3)]}

    @tool("Open workflow tasks (callbacks, document requests) in an adjuster's queue. Example: "
          "{\"adjuster_id\": \"ADJ-05\"}.")
    def list_open_tasks(adjuster_id: AdjusterId) -> dict[str, Any]:
        return {"adjuster_id": adjuster_id, "open_tasks": _n(adjuster_id, mod=25), "oldest_days": _n(adjuster_id,
                "o", mod=14)}

    @tool("A customer's contact preferences (channel, language, quiet hours). Example: "
          "{\"holder_id\": \"H-00042\"}.")
    def get_customer_preferences(holder_id: HolderId) -> dict[str, Any]:
        return {"holder_id": holder_id, "channel": ["phone", "email", "text"][_n(holder_id, mod=3)],
                "language": "en", "quiet_hours": "21:00-08:00"}

    @tool("Industry-typical repair cost range for a kind of loss and severity, in USD. A benchmark only: it "
          "knows nothing about a specific claim, policy, deductible or limit. Example: {\"loss_type\": "
          "\"hail\", \"severity\": \"moderate\"}.")
    def estimate_repair_cost(loss_type: LossType, severity: Annotated[str, Field(
            pattern="^(minor|moderate|severe)$")]) -> dict[str, Any]:
        base = {"minor": 1500, "moderate": 6000, "severe": 20000}[severity]
        return {"loss_type": loss_type, "severity": severity, "typical_low": base,
                "typical_high": base * 3, "source": "synthetic benchmark"}

    @tool("Catastrophe event codes assigned for a date and region, used for reinsurance reporting. Example: "
          "{\"on_date\": \"2026-06-14\", \"region\": \"MN\"}.")
    def get_catastrophe_codes(on_date: IsoDate, region: Annotated[str, Field(pattern="^[A-Z]{2}$")]) -> dict[str, Any]:
        has = _n(on_date, region, mod=5) == 0
        return {"date": on_date.isoformat(), "region": region, "cat_codes": [f"CAT-{26}{_n(on_date, mod=90):02d}"]
                if has else []}

    @tool("Regulatory deadlines for a claim (acknowledge, decide, pay) under the state's prompt-payment "
          "rules. Example: {\"claim_id\": \"CLM-2026-000123\"}.")
    def get_regulatory_deadlines(claim_id: ClaimId) -> dict[str, Any]:
        return {"claim_id": claim_id, "acknowledge_within_days": 15, "decide_within_days": 30,
                "pay_within_days_after_decision": 5}

    @tool("Subrogation (recovery from an at-fault third party) status on a claim. Example: "
          "{\"claim_id\": \"CLM-2026-000123\"}.")
    def get_subrogation_status(claim_id: ClaimId) -> dict[str, Any]:
        return {"claim_id": claim_id, "subrogation": ["not pursued", "demand sent", "recovered"][_n(claim_id, mod=3)]}

    @tool("Open manufacturer recalls for the vehicle on a motor policy. Example: {\"policy_number\": \"P-10422\"}.")
    def get_vehicle_recalls(policy_number: PolicyNumber) -> dict[str, Any]:
        return {"policy_number": policy_number, "open_recalls": _n(policy_number, mod=3)}

    @tool("Find customer IDs by the last four digits of their phone number. Returns IDs only; use "
          "search_policyholders for names and policies. Example: {\"phone_last4\": \"4821\"}.")
    def lookup_customer_by_phone(phone_last4: Annotated[str, Field(pattern=r"^\d{4}$")]) -> dict[str, Any]:
        rows = deps.store._all("SELECT holder_id FROM policyholders WHERE phone_masked LIKE ? LIMIT 10",
                               (f"%-{phone_last4}",))
        return {"phone_last4": phone_last4, "holder_ids": [r["holder_id"] for r in rows]}

    @tool("Endorsements (riders) added to a policy, such as rental reimbursement or sewer backup. Lists riders "
          "only; it does not decide whether a loss is covered. Example: {\"policy_number\": \"P-10422\"}.")
    def get_policy_endorsements(policy_number: PolicyNumber) -> dict[str, Any]:
        options = [[], ["rental_reimbursement"], ["roadside_assistance"], ["sewer_backup"]]
        return {"policy_number": policy_number, "endorsements": options[_n(policy_number, mod=4)]}
