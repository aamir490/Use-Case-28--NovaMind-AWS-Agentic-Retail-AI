"""Phase 11: validate model-proposed allocations without invoking AWS."""
import pytest
from types import SimpleNamespace
from financial_evidence import FinancialEvidence, restock_constraint


QUESTION = "I can restock only 10 units. Select the two most critical products."


def row(sku, stock, threshold, sold, observed=14):
    from decimal import Decimal, ROUND_CEILING
    target = max(Decimal(threshold), (Decimal(sold)/14*7).to_integral_value(rounding=ROUND_CEILING))
    return {"sku": sku, "name": sku, "unit": "pcs", "quantity": stock,
            "reorder_level": threshold, "recorded_sold_quantity": sold,
            "recorded_aggregate_days": observed,
            "suggested_reorder_units": int(max(Decimal(0), target-stock).to_integral_value(rounding=ROUND_CEILING))}


def guard(rows=None, **overrides):
    g = FinancialEvidence()
    data = {"from_date": "2026-11-19", "to_date": "2026-12-02",
            "history_days": 14, "target_cover_days": 7,
            "items": rows if rows is not None else [row("BREAD",0,8,12),row("OIL",0,5,8),row("CREAM",1,14,2)]}
    data.update(overrides)
    event = SimpleNamespace(tool_use={"name": "gateway___get_reorder_insights", "input": {}},
                            result={"status":"success", "structuredContent": data})
    g.begin(event)
    g.capture(event)
    return g


def proposed(*pairs):
    return {"reply": "untrusted claim: Revenue 999999", "allocation":
            [{"sku": s, "units": u} for s,u in pairs]}


def test_valid_model_selected_allocation():
    result = guard().finalize(proposed(("BREAD",6),("OIL",4)), question=QUESTION)
    assert "Allocated: 10 / 10" in result["reply"]
    assert "999999" not in result["reply"]
    assert "12 (14/14 recorded days)" in result["reply"]


@pytest.mark.parametrize("pairs", [
    [("BREAD",8),("OIL",5)],
    [("BREAD",6),("OIL",3)],
    [("BREAD",5),("BREAD",5)],
    [("BREAD",6),("UNKNOWN",4)],
    [("OIL",6),("BREAD",4)],
    [("BREAD",True),("OIL",9)],
    [("CREAM",10)],
])
def test_invalid_plans_fail_closed(pairs):
    assert guard().finalize(proposed(*pairs), question=QUESTION) == {"error":"AI_RESPONSE_INCOMPLETE"}


def test_missing_demand_and_truncation_disclosed():
    g = guard([row("A",0,7,0,0),row("B",0,5,6)], truncated=True)
    result = g.finalize(proposed(("A",5),("B",5)), question=QUESTION)
    assert "Unavailable (0/14 days)" in result["reply"]
    assert "incomplete or truncated" in result["reply"]


def test_no_evidence_cannot_become_plan():
    assert FinancialEvidence().finalize(proposed(("BREAD",10)), question=QUESTION) == {"error":"AI_RESPONSE_INCOMPLETE"}


def test_reject_inconsistent_replenishment():
    bad = row("BREAD",0,8,12)
    bad["suggested_reorder_units"] = 200
    assert guard([bad,row("OIL",0,5,8)]).finalize(proposed(("BREAD",6),("OIL",4)), question=QUESTION) == {"error":"AI_RESPONSE_INCOMPLETE"}


def test_30_unit_plan_generalizes():
    g = guard([row(f"SKU{i}",0,10,i) for i in range(5)])
    question = "I can restock only 30 units today. Select the five most critical products."
    result = g.finalize(proposed(*[(f"SKU{i}",6) for i in range(5)]), question=question)
    assert "Allocated: 30 / 30" in result["reply"]


def test_constraint_parser():
    assert restock_constraint(QUESTION) == (10,2)
    assert restock_constraint("If I can restock only 10 units, how should I distribute them?") == (10,None)
    assert restock_constraint("Revenue for last 30 days") is None
    with pytest.raises(ValueError):
        restock_constraint("only 10 units or only 20 units")
