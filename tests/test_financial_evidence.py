
import json
from types import SimpleNamespace

from financial_evidence import FinancialEvidence


def event(amount=7122800, daily=7122800, status="success"):
    data = {
        "currency": "INR",
        "sku": None,
        "from_date": "2026-11-25",
        "to_date": "2026-12-01",
        "recorded_days": 1,
        "total_sales_paise": amount,
        "total_sold_quantity": "370",
        "days": [{
            "date": "2026-11-25",
            "sales_paise": daily,
            "sold_quantity": "370"
        }]
    }

    return SimpleNamespace(
        tool_use={
            "name": "gateway___get_sales_summary",
            "input": {
                "from_date": data["from_date"],
                "to_date": data["to_date"]
            }
        },
        result={
            "status": status,
            "content": [{"text": json.dumps(data)}]
        }
    )


def test_model_currency_error_cannot_reach_user():
    guard = FinancialEvidence()
    e = event()
    guard.begin(e)
    guard.capture(e)

    result = guard.finalize({"reply": "Revenue: \u20b97,122.80"})

    assert "\u20b971,228.00" in result["reply"]
    assert "\u20b97,122.80" not in result["reply"]


def test_inconsistent_financial_evidence_rejected():
    guard = FinancialEvidence()
    e = event(daily=712280)
    guard.begin(e)
    guard.capture(e)

    assert guard.finalize({"reply": "ok"}) == {
        "error": "AI_RESPONSE_INCOMPLETE"
    }


def test_failed_tool_rejected():
    guard = FinancialEvidence()
    e = event(status="error")
    guard.begin(e)
    guard.capture(e)

    assert "error" in guard.finalize({"reply": "invented total"})


def test_missing_tool_result_rejected():
    guard = FinancialEvidence()
    guard.begin(event())

    assert "error" in guard.finalize({"reply": "invented total"})


def test_structured_content_supported():
    guard = FinancialEvidence()
    e = event()
    data = json.loads(e.result["content"][0]["text"])
    e.result = {"status": "success", "structuredContent": data}

    guard.begin(e)
    guard.capture(e)

    assert "\u20b971,228.00" in guard.finalize({"reply": "ok"})["reply"]


def test_nonfinancial_response_preserved():
    guard = FinancialEvidence()
    assert guard.finalize({"reply": "Hello"}) == {"reply": "Hello"}
