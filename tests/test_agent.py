"""The agent's contract, without calling a model (the real-model check is scripts/eval_agent.py)."""
import os
import sys
from unittest import mock

import pytest
from pydantic import ValidationError

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "agent"))
import main  # noqa: E402
import shop_agent  # noqa: E402
from shop_agent import Item, Understood  # noqa: E402


def fake_agent(result: Understood):
    agent = mock.Mock()
    agent.return_value.structured_output = result
    return agent


def test_understand_asks_for_the_typed_result():
    want = Understood(intent="sale", items=[Item(product="bread", quantity=3)], language="en", reply="Got it: 3 bread.")
    agent = fake_agent(want)
    assert shop_agent.understand("  sold 3 bread ", agent) == want
    agent.assert_called_once_with("sold 3 bread", structured_output_model=Understood)


def test_long_messages_are_cut():
    agent = fake_agent(Understood(intent="other", language="en", reply="ok"))
    shop_agent.understand("x" * 5000, agent)
    assert len(agent.call_args.args[0]) == 1000


def test_only_known_intents_and_languages():
    with pytest.raises(ValidationError):
        Understood(intent="delete_everything", language="en", reply="")
    with pytest.raises(ValidationError):
        Understood(intent="sale", language="de", reply="")


def test_entrypoint_returns_json_and_skips_empty_text():
    assert main.invoke({"text": "   "})["reply"] == ""
    want = Understood(intent="credit", customer="Karim", amount_mad=40, language="en", reply="Karim owes 40 dh.")
    with mock.patch.object(main, "understand", return_value=want):
        out = main.invoke({"text": "Karim owes 40 dh"})
    assert out["intent"] == "credit" and out["amount_mad"] == 40


def test_model_is_nova_2_lite_by_default():
    assert shop_agent.MODEL_ID == "us.amazon.nova-2-lite-v1:0"


def test_tool_calls_always_get_the_real_shop_and_message():
    hook = shop_agent.TrustedIds("casa-01", "wamid.A", "2026-11-29T10:00:00Z")
    event = mock.Mock(tool_use={"name": "shop-tools___record_sale",
                                "input": {"shop_id": "rabat-02", "message_id": "fake", "items": [{"product": "milk", "quantity": 1}]}})
    hook.on_tool_call(event)
    assert event.tool_use["input"] == {"shop_id": "casa-01", "message_id": "wamid.A", "at": "2026-11-29T10:00:00Z",
                                       "items": [{"product": "milk", "quantity": 1}]}


def test_no_tools_without_a_shop(monkeypatch):
    monkeypatch.setattr(shop_agent, "GATEWAY_URL", "https://gw.example/mcp")
    with mock.patch.object(shop_agent, "shop_tools") as tools, mock.patch.object(shop_agent, "make_agent") as make:
        make.return_value.return_value.structured_output = Understood(intent="other", language="en", reply="hi")
        shop_agent.understand("hello")                                   # e.g. the eval script: no shop, no tools
    tools.assert_not_called()


def test_retail_hook_overwrites_all_untrusted_execution_fields():
    payload = {"shop_id": "casa-01", "command_id": "real", "lease_epoch": "2", "execution_token": "real-token"}
    hook = shop_agent.RetailContext(payload)
    event = mock.Mock(tool_use={"input": {"shop_id": "other", "command_id": "fake",
                                        "lease_epoch": "1", "execution_token": "fake", "sku": "SKU-MILK-001"}})
    hook.on_tool_call(event)
    assert event.tool_use["input"] == {**payload, "sku": "SKU-MILK-001"}


def test_deployed_runtime_rejects_legacy_mode(monkeypatch):
    monkeypatch.setenv("RETAIL_ONLY", "true")
    with pytest.raises(ValueError):
        main.invoke({"text": "legacy"})
    with mock.patch.object(main, "answer_retail", return_value={"reply": "ok"}) as answer:
        assert main.invoke({"mode": "retail_question"}) == {"reply": "ok"}
        answer.assert_called_once()



def test_retail_response_finalization():
    from types import SimpleNamespace

    finalize = shop_agent._finalize_retail_answer
    failure = {"error": "AI_RESPONSE_INCOMPLETE"}

    assert finalize(SimpleNamespace(
        structured_output=None, stop_reason="max_tokens"
    )) == failure

    assert finalize(SimpleNamespace(
        structured_output=None, stop_reason="end_turn"
    )) == failure

    assert finalize(SimpleNamespace(
        structured_output=shop_agent.RetailAnswer(reply=""),
        stop_reason="end_turn"
    )) == failure

    assert finalize(SimpleNamespace(
        structured_output=shop_agent.RetailAnswer(reply="x" * 4001),
        stop_reason="end_turn"
    )) == failure

    assert finalize(SimpleNamespace(
        structured_output=shop_agent.RetailAnswer(reply="7 units"),
        stop_reason="max_tokens"
    )) == failure

    assert finalize(SimpleNamespace(
        structured_output=shop_agent.RetailAnswer(reply="7 units"),
        stop_reason="end_turn"
    )) == {"reply": "7 units"}



def test_business_date_context():
    from datetime import date

    context = shop_agent.business_date_context(date(2026, 12, 2))

    assert "Trusted business date: 2026-12-02" in context
    assert "Yesterday: 2026-12-01" in context
    assert "2026-11-25 through 2026-12-01" in context
    assert "2026-11-18 through 2026-12-01" in context
    assert "2026-11-02 through 2026-12-01" in context


def test_business_date_context_year_boundary():
    from datetime import date

    context = shop_agent.business_date_context(date(2027, 1, 1))

    assert "Yesterday: 2026-12-31" in context
    assert "2026-12-25 through 2026-12-31" in context
