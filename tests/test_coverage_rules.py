from claims_mcp.coverage import COMP, RULES, STATUS_TRANSITIONS, TPFT, evaluate

POLICY = {"line": "motor", "product": COMP, "status": "active", "inception_date": "2026-01-01",
          "expiry_date": "2027-01-01", "ended_date": None}
COVS = {"collision": (10_000, 500), "comprehensive": (10_000, 250), "liability": (100_000, 0)}


def test_term_is_inclusive_start_exclusive_end():
    assert not evaluate(POLICY, COVS, "hail", "2025-12-31").covered
    assert evaluate(POLICY, COVS, "hail", "2026-01-01").covered
    assert evaluate(POLICY, COVS, "hail", "2026-12-31").covered
    assert evaluate(POLICY, COVS, "hail", "2027-01-01").rule_id == "R-TERM-AFTER"


def test_payable_subtracts_deductible_and_caps_at_limit():
    assert evaluate(POLICY, COVS, "auto_collision", "2026-05-01", 3000).payable == 2500
    assert evaluate(POLICY, COVS, "auto_collision", "2026-05-01", 400).payable == 0
    assert evaluate(POLICY, COVS, "auto_collision", "2026-05-01", 50_000).payable == 10_000


def test_tpft_excludes_own_damage():
    tpft = {**POLICY, "product": TPFT}
    covs = {"fire_theft": (8000, 250), "liability": (50_000, 0)}
    assert evaluate(tpft, covs, "auto_collision", "2026-05-01").rule_id == "R-MT-COLLISION-EXCL"
    assert evaluate(tpft, covs, "theft", "2026-05-01").coverage_code == "fire_theft"


def test_ended_policy():
    lapsed = {**POLICY, "status": "lapsed", "ended_date": "2026-06-01"}
    assert evaluate(lapsed, COVS, "theft", "2026-05-31").covered
    assert evaluate(lapsed, COVS, "theft", "2026-06-01").rule_id == "R-STATUS-LAPSED"
    cancelled = {**lapsed, "status": "cancelled"}
    assert evaluate(cancelled, COVS, "theft", "2026-06-01").rule_id == "R-STATUS-CANCELLED"


def test_every_line_product_loss_type_has_exactly_one_rule():
    combos = {("motor", COMP), ("motor", TPFT), ("home", "Homeowners")}
    for line, product in combos:
        for lt in ("auto_collision", "hail", "water_damage", "theft", "liability"):
            hits = [r for r in RULES if r.kind == "product" and (r.line, r.product, r.loss_type) == (line, product, lt)]
            assert len(hits) == 1, (line, product, lt)


def test_transitions_are_closed_over_statuses():
    statuses = set(STATUS_TRANSITIONS)
    assert all(set(targets) <= statuses for targets in STATUS_TRANSITIONS.values())
