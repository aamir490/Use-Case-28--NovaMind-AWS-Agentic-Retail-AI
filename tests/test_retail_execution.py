"""Local end-to-end command and MCP authorization contracts; no live AWS calls."""
import json
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock
from uuid import uuid4

import pytest

from commands import handler as commands
from dispatcher import handler as dispatcher
from shared import keys
from tools import handler as tools


@pytest.fixture
def retail(aws, monkeypatch):
    table = aws["table"]
    monkeypatch.setattr(commands, "_table", table)
    monkeypatch.setattr(tools, "_table", table)
    table.put_item(Item={**keys.shop("casa-01"), "currency": "INR", "timezone": "Asia/Kolkata"})
    table.put_item(Item={**keys.membership("user-01", "casa-01"), "state": "ACTIVE", "role": "editor"})
    table.put_item(Item={**keys.sku("casa-01", "SKU-MILK-001"), "sku": "SKU-MILK-001", "currency": "INR",
                         "unit_price_paise": 500, "unit_cost_paise": 300})
    return table


def make_command(request, *, confirm=False):
    row = commands.create_command(shop_id="casa-01", actor_sub="user-01", role="ignored",
                                  idempotency_key=str(uuid4()), request=request, await_confirmation=confirm)
    if confirm:
        row = commands.confirm_command("casa-01", row["command_id"], "user-01", row["proposal_hash"])
    return row


def published(table, row):
    table.update_item(Key=keys.command("casa-01", row["command_id"]), UpdateExpression="SET publish_state=:p",
                      ExpressionAttributeValues={":p": "PUBLISHED"})
    return {"shop_id": "casa-01", "command_id": row["command_id"]}


def test_confirmed_mutation_executes_once_without_model(retail, monkeypatch):
    row = make_command({"kind": "RESTOCK", "lines": [{"sku": "SKU-MILK-001", "quantity": 3}]}, confirm=True)
    envelope = published(retail, row)
    ask = mock.Mock(side_effect=AssertionError("model must not execute mutation"))
    monkeypatch.setattr(dispatcher, "_ask_retail", ask)
    dispatcher.handle_command(envelope)
    dispatcher.handle_command(envelope)
    assert retail.get_item(Key=keys.inventory("casa-01", "SKU-MILK-001"))["Item"]["quantity"] == Decimal(3)
    assert commands.get_command("casa-01", row["command_id"])["status"] == "COMPLETED"
    ask.assert_not_called()


def test_revoked_membership_blocks_confirmed_execution(retail):
    row = make_command({"kind": "RESTOCK", "lines": [{"sku": "SKU-MILK-001", "quantity": 3}]}, confirm=True)
    envelope = published(retail, row)
    retail.put_item(Item={**keys.membership("user-01", "casa-01"), "state": "INACTIVE", "role": "editor"})
    dispatcher.handle_command(envelope)
    assert commands.get_command("casa-01", row["command_id"])["error_code"] == "FORBIDDEN"
    assert "Item" not in retail.get_item(Key=keys.inventory("casa-01", "SKU-MILK-001"))


def test_question_uses_live_lease_and_persists_result(retail, monkeypatch):
    row = make_command({"kind": "QUESTION", "text": "Stock?"})
    envelope = published(retail, row)
    retail.put_item(Item={**keys.inventory("casa-01", "SKU-MILK-001"), "quantity": 7})
    def answer(command):
        ctx = SimpleNamespace(client_context=SimpleNamespace(custom={"bedrockAgentCoreToolName": "shop-tools___get_inventory"}))
        args = {"shop_id": command["shop_id"], "command_id": command["command_id"],
                "lease_epoch": str(command["lease_epoch"]), "execution_token": command["execution_token"]}
        assert tools.retail_handler(args, ctx)["items"] == [{"sku": "SKU-MILK-001", "quantity": "7"}]
        for modified in ({"shop_id": "other"}, {"lease_epoch": "99"}, {"execution_token": "0" * 64}):
            assert "error" in tools.retail_handler({**args, **modified}, ctx)
        legacy = SimpleNamespace(client_context=SimpleNamespace(custom={"bedrockAgentCoreToolName": "shop-tools___record_sale"}))
        assert "error" in tools.retail_handler(args, legacy)
        return {"reply": "7 units"}
    monkeypatch.setattr(dispatcher, "_ask_retail", answer)
    dispatcher.handle_command(envelope)
    stored = commands.get_command("casa-01", row["command_id"])
    assert stored["status"] == "COMPLETED" and stored["result"] == {"reply": "7 units"}
    assert "execution_token" not in stored


def test_fifo_failure_retries_remaining_messages(monkeypatch):
    handle = mock.Mock(side_effect=RuntimeError("temporary"))
    monkeypatch.setattr(dispatcher, "handle_command", handle)
    event = {"Records": [{"messageId": str(n), "body": json.dumps({"shop_id": "casa-01", "command_id": str(uuid4())})}
                         for n in range(2)]}
    assert dispatcher.command_handler(event, None) == {"batchItemFailures": [{"itemIdentifier": "0"}, {"itemIdentifier": "1"}]}
    assert handle.call_count == 1


def test_unconfirmed_mutation_cannot_execute_even_if_enqueued(retail):
    row = make_command({"kind": "RESTOCK", "lines": [{"sku": "SKU-MILK-001", "quantity": 3}]})
    dispatcher.handle_command(published(retail, row))
    assert commands.get_command("casa-01", row["command_id"])["error_code"] == "CONFIRMATION_REQUIRED"
    assert "Item" not in retail.get_item(Key=keys.inventory("casa-01", "SKU-MILK-001"))


def test_mcp_rechecks_membership_after_lease_claim(retail):
    row = make_command({"kind": "QUESTION", "text": "Stock?"})
    published(retail, row)
    lease = commands.acquire_lease("casa-01", row["command_id"])
    args = {"shop_id": "casa-01", "command_id": row["command_id"], "lease_epoch": str(lease["lease_epoch"]),
            "execution_token": lease["execution_token"]}
    context = SimpleNamespace(client_context=SimpleNamespace(custom={"bedrockAgentCoreToolName": "shop-tools___get_inventory"}))
    assert "items" in tools.retail_handler(args, context)
    retail.put_item(Item={**keys.membership("user-01", "casa-01"), "state": "INACTIVE", "role": "editor"})
    assert "error" in tools.retail_handler(args, context)



def _security_context():
    return SimpleNamespace(client_context=SimpleNamespace(
        custom={"bedrockAgentCoreToolName": "shop-tools___get_inventory"}))


def _security_args(row):
    return {
        "shop_id": row["shop_id"],
        "command_id": row["command_id"],
        "lease_epoch": str(row["lease_epoch"]),
        "execution_token": row["execution_token"],
    }


def test_expired_execution_token_is_rejected(retail):
    row = make_command({"kind": "QUESTION", "text": "Stock?"})
    published(retail, row)
    lease = commands.acquire_lease(
        "casa-01", row["command_id"],
        now="2000-01-01T00:00:00Z"
    )
    assert "error" in tools.retail_handler(
        _security_args(lease), _security_context()
    )


def test_recovered_lease_invalidates_previous_token(retail):
    row = make_command({"kind": "QUESTION", "text": "Stock?"})
    published(retail, row)
    old = commands.acquire_lease(
        "casa-01", row["command_id"],
        now="2000-01-01T00:00:00Z"
    )
    new = commands.acquire_lease("casa-01", row["command_id"])

    assert new["lease_epoch"] > old["lease_epoch"]
    assert new["execution_token"] != old["execution_token"]
    assert "error" in tools.retail_handler(
        _security_args(old), _security_context()
    )
    assert "items" in tools.retail_handler(
        _security_args(new), _security_context()
    )


def test_role_downgrade_blocks_confirmed_write(retail):
    row = make_command({
        "kind": "RESTOCK",
        "lines": [{"sku": "SKU-MILK-001", "quantity": 5}]
    }, confirm=True)

    envelope = published(retail, row)

    retail.put_item(Item={
        **keys.membership("user-01", "casa-01"),
        "state": "ACTIVE", "role": "viewer"
    })

    dispatcher.handle_command(envelope)

    stored = commands.get_command("casa-01", row["command_id"])
    assert stored["error_code"] == "FORBIDDEN"
    assert "Item" not in retail.get_item(
        Key=keys.inventory("casa-01", "SKU-MILK-001")
    )


def test_forged_queue_identity_is_rejected(retail):
    row = make_command({"kind": "QUESTION", "text": "Stock?"})
    envelope = published(retail, row)

    with pytest.raises(ValueError):
        dispatcher.handle_command({
            **envelope, "actor_sub": "forged-admin", "role": "owner"
        })

    stored = commands.get_command("casa-01", row["command_id"])
    assert stored["status"] == "ACCEPTED"
    assert "execution_token" not in stored


def test_permission_revocation_during_agent_execution(retail, monkeypatch):
    row = make_command({"kind": "QUESTION", "text": "Stock?"})

    def answer(command):
        retail.put_item(Item={
            **keys.membership("user-01", "casa-01"),
            "state": "INACTIVE", "role": "editor"
        })
        return {"reply": "Sensitive inventory result"}

    monkeypatch.setattr(dispatcher, "_ask_retail", answer)
    dispatcher.handle_command(published(retail, row))

    stored = commands.get_command("casa-01", row["command_id"])
    assert stored["status"] == "FAILED"
    assert stored["error_code"] == "FORBIDDEN"
    assert "Sensitive inventory result" not in str(stored["result"])
    assert "execution_token" not in stored


def test_command_status_never_exposes_execution_token(retail, monkeypatch):
    from webapi import handler as webapi

    monkeypatch.setattr(webapi, "_table", retail)

    row = make_command({"kind": "QUESTION", "text": "Stock?"})
    published(retail, row)
    lease = commands.acquire_lease("casa-01", row["command_id"])

    event = {
        "routeKey": "GET /v1/shops/{shop_id}/commands/{command_id}",
        "pathParameters": {
            "shop_id": "casa-01",
            "command_id": row["command_id"]
        },
        "requestContext": {"authorizer": {"jwt": {"claims": {
            "token_use": "access", "sub": "user-01"
        }}}}
    }

    response = webapi.handler(event, None)
    assert response["statusCode"] == 200
    assert lease["execution_token"] not in response["body"]
    assert "execution_token" not in json.loads(response["body"])



def test_incomplete_ai_response_is_terminal(retail, monkeypatch):
    row = make_command({"kind": "QUESTION", "text": "Detailed report"})
    envelope = published(retail, row)

    ask = mock.Mock(return_value={"error": "AI_RESPONSE_INCOMPLETE"})
    monkeypatch.setattr(dispatcher, "_ask_retail", ask)

    dispatcher.handle_command(envelope)

    stored = commands.get_command("casa-01", row["command_id"])

    assert stored["status"] == "FAILED"
    assert stored["error_code"] == "AI_RESPONSE_INCOMPLETE"
    assert "execution_token" not in stored

    dispatcher.handle_command(envelope)
    assert ask.call_count == 1
