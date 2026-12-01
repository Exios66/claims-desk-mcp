import pytest
from mcp import Client

pytestmark = pytest.mark.anyio


async def call(server, tool, args):
    async with Client(server) as c:
        return await c.call_tool(tool, args)


async def test_search_by_name_policy_and_zip(make_server, fixtures):
    s = make_server()
    r = await call(s, "search_policyholders", {"name": "dana ortiz"})
    assert [m["holder_id"] for m in r.structured_content["matches"]] == ["H-00001"]
    r = await call(s, "search_policyholders", {"policy_number": "P-10004"})
    assert r.structured_content["matches"][0]["holder_id"] == "H-00003"
    dup = fixtures["duplicate_name"]["holders"]
    r = await call(s, "search_policyholders", {"name": "Jordan Reyes"})
    assert r.structured_content["total_matches"] == 2
    r = await call(s, "search_policyholders", {"name": "Reyes", "zip": dup[0]["zip"]})
    assert "H-00002" in [m["holder_id"] for m in r.structured_content["matches"]]
    assert "H-00003" not in [m["holder_id"] for m in r.structured_content["matches"]]


async def test_search_caps_results_and_masks_phones(make_server):
    r = await call(make_server(), "search_policyholders", {"name": "an"})
    sc = r.structured_content
    assert len(sc["matches"]) == 10 and sc["truncated"] and sc["total_matches"] > 10
    assert all(m["phone_masked"].startswith("(***) ***-") for m in sc["matches"])


async def test_search_needs_an_argument_and_treats_wildcards_literally(make_server):
    r = await call(make_server(), "search_policyholders", {})
    assert r.is_error and "at least one" in r.content[0].text
    r = await call(make_server(), "search_policyholders", {"name": "%%"})
    assert r.structured_content["total_matches"] == 0


async def test_get_policy(make_server):
    r = await call(make_server(), "get_policy", {"policy_number": "P-10001"})
    sc = r.structured_content
    assert sc["holder_name"] == "Dana Ortiz" and sc["line"] == "home" and sc["status"] == "active"
    assert {c["coverage_code"]: c["deductible"] for c in sc["coverages"]}["dwelling"] == 1000


@pytest.mark.parametrize("tool,args,needle", [
    ("get_policy", {"policy_number": "10001"}, "pattern"),
    ("get_policy", {"policy_number": "P-99999"}, "not found"),
    ("get_claim", {"claim_id": "CLM-26-1"}, "pattern"),
    ("check_coverage", {"policy_number": "P-10001", "loss_type": "flood", "loss_date": "2026-10-18"}, "loss_type"),
    ("check_coverage", {"policy_number": "P-10001", "loss_type": "hail", "loss_date": "18/10/2026"}, "loss_date"),
    ("list_claims", {"policy_number": "P-10001", "statuses": ["pending"]}, "statuses"),
    ("list_claims", {"policy_number": "P-10001", "loss_date_from": "2026-12-01",
                     "loss_date_to": "2026-01-01"}, "after"),
])
async def test_bad_arguments_fail_with_a_clear_message(make_server, tool, args, needle):
    r = await call(make_server(), tool, args)
    assert r.is_error
    assert needle in r.content[0].text


async def test_list_claims_filters(make_server, fixtures):
    s = make_server()
    r = await call(s, "list_claims", {"policy_number": "P-10005"})
    assert r.structured_content["total_matches"] == 2
    r = await call(s, "list_claims", {"policy_number": "P-10005", "statuses": ["denied"]})
    assert [c["claim_id"] for c in r.structured_content["claims"]] == [fixtures["lapsed_policy"]["claim_after_lapse"]]
    r = await call(s, "list_claims", {"policy_number": "P-10005", "loss_date_to": "2026-03-01"})
    assert [c["claim_id"] for c in r.structured_content["claims"]] == [fixtures["lapsed_policy"]["claim_before_lapse"]]


async def test_get_claim_has_notes_and_adjuster_but_not_ground_truth(make_server, fixtures):
    r = await call(make_server(), "get_claim", {"claim_id": fixtures["demo"]["hail_claim"]})
    sc = r.structured_content
    assert sc["adjuster"]["adjuster_id"] == "ADJ-05"
    assert sc["notes_total"] == 2 and sc["notes"][0]["created_at"] > sc["notes"][1]["created_at"]
    assert "ultimate_amount" not in sc


async def test_check_coverage_answers_match_fixtures(make_server, fixtures):
    s = make_server()
    demo = fixtures["demo"]["expected"]
    r = await call(s, "check_coverage", {"policy_number": "P-10001", "loss_type": "hail",
                                         "loss_date": "2026-10-18", "claimed_amount": 14850})
    sc = r.structured_content
    assert (sc["covered"], sc["rule_id"], sc["deductible"], sc["payable_amount"]) == (
        demo["covered"], demo["rule_id"], demo["deductible"], demo["payable"])
    cases = [
        ({"policy_number": "P-10006", "loss_type": "water_damage", "loss_date": "2026-03-31"}, False, "R-TERM-BEFORE"),
        ({"policy_number": "P-10006", "loss_type": "water_damage", "loss_date": "2026-04-01"}, True, "R-H-WATER"),
        ({"policy_number": "P-10005", "loss_type": "auto_collision", "loss_date": "2026-06-12"}, False,
         "R-STATUS-LAPSED"),
        ({"policy_number": "P-10005", "loss_type": "hail", "loss_date": "2026-02-03"}, True, "R-MC-HAIL"),
        ({"policy_number": "P-10001", "loss_type": "auto_collision", "loss_date": "2026-10-18"}, False,
         "R-H-COLLISION-NA"),
        ({"policy_number": "P-10001", "loss_type": "hail", "loss_date": "2027-03-14"}, False, "R-TERM-AFTER"),
    ]
    for args, covered, rule in cases:
        sc = (await call(s, "check_coverage", args)).structured_content
        assert (sc["covered"], sc["rule_id"]) == (covered, rule), args
    over = fixtures["over_limit"]["expected"]
    sc = (await call(s, "check_coverage", {"policy_number": "P-10007", "loss_type": "auto_collision",
                                           "loss_date": "2026-10-30", "claimed_amount": 14200})).structured_content
    assert (sc["limit"], sc["payable_amount"]) == (over["limit"], over["payable"])


async def test_risk_tier(make_server):
    sc = (await call(make_server(), "get_risk_tier", {"policy_number": "P-10002"})).structured_content
    assert 0 <= sc["score"] <= 100 and sc["is_stub"] and len(sc["top_factors"]) == 3
    r = await call(make_server(), "get_risk_tier", {"policy_number": "P-10001"})
    assert r.is_error and "only for motor" in r.content[0].text
