"""Phase 11H: repair only invalid model proposals, never invalid evidence."""
import json
from financial_evidence import finalize_with_repair
from test_restock_decision import guard, row, proposed, QUESTION


def test_invalid_total_corrected_once(caplog):
    g = guard()
    calls = []
    def repair(code, feedback):
        calls.append(code)
        assert json.loads(feedback)["target_units"] == 10
        return proposed(("BREAD", 6), ("OIL", 4))
    out = finalize_with_repair(g, proposed(("BREAD", 6), ("OIL", 3)), QUESTION, repair)
    assert "Allocated: 10 / 10" in out["reply"]
    assert calls == ["TOTAL_QUANTITY_MISMATCH"]
    assert "state=VALIDATED" in caplog.text
    assert "999999" not in caplog.text


def test_missing_allocation_repaired():
    out = finalize_with_repair(guard(), {"reply": "ok"}, QUESTION,
                               lambda *_: proposed(("BREAD", 6), ("OIL", 4)))
    assert "Allocated: 10 / 10" in out["reply"]


def test_five_products_and_thirty_units_repaired():
    g = guard([row(f"SKU{i}", 0, 10, i) for i in range(5)])
    question = "I can restock only 30 units. Select exactly five products."
    out = finalize_with_repair(g, proposed(("SKU0", 10)), question,
                               lambda *_: proposed(*[(f"SKU{i}", 6) for i in range(5)]))
    assert "Allocated: 30 / 30" in out["reply"]


def test_invalid_repair_stops_after_one_attempt():
    calls = []
    def repair(*args):
        calls.append(1)
        return proposed(("UNKNOWN", 10))
    out = finalize_with_repair(guard(), proposed(("BREAD", 10)), QUESTION, repair)
    assert out == {"error": "AI_RESPONSE_INCOMPLETE"}
    assert calls == [1]


def test_invalid_evidence_never_repaired():
    bad = row("BREAD", 0, 8, 12)
    bad["suggested_reorder_units"] = 999
    calls = []
    out = finalize_with_repair(guard([bad]), proposed(("BREAD", 8)), QUESTION,
                               lambda *_: calls.append(1))
    assert out == {"error": "AI_RESPONSE_INCOMPLETE"}
    assert calls == []


def test_valid_plan_does_not_retry():
    calls = []
    out = finalize_with_repair(guard(), proposed(("BREAD", 6), ("OIL", 4)), QUESTION,
                               lambda *_: calls.append(1))
    assert "Allocated: 10 / 10" in out["reply"]
    assert calls == []


def test_repair_exception_fails_closed(caplog):
    def repair(*args):
        raise RuntimeError("private detail should not appear in diagnostics")
    out = finalize_with_repair(guard(), proposed(("BREAD", 10)), QUESTION, repair)
    assert out == {"error": "AI_RESPONSE_INCOMPLETE"}
    assert "private detail" not in caplog.text
