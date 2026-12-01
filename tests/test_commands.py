"""Phase 04E durable command ledger and stream publisher contracts."""
import os
from unittest import mock
from uuid import uuid4

import boto3
import pytest

from shared import keys


@pytest.fixture
def command_aws(aws):
    from commands import handler as commands

    commands._table = None
    commands._sqs = None
    os.environ["COMMAND_QUEUE_URL"] = aws["queue"]
    return commands, aws["table"], aws["queue"]


def create(commands, token, request=None):
    return commands.create_command(shop_id="casa-01", actor_sub="user-01", role="editor",
                                   idempotency_key=token, request=request or {"kind": "SALE", "sku": "SKU-MILK-001"})


def stream_event(command, event_id="stream-1"):
    return {"Records": [{"eventID": event_id, "eventName": "INSERT", "dynamodb": {"NewImage": {
        "command_id": {"S": command["command_id"]}, "shop_id": {"S": command["shop_id"]},
        "status": {"S": command["status"]}}}}]}


def test_publisher_failure_keeps_pending_command_and_retry_publishes(command_aws):
    commands, table, _queue = command_aws
    command = create(commands, str(uuid4()))
    sender = mock.Mock()
    sender.send_message.side_effect = [RuntimeError("SQS unavailable"), {"MessageId": "message-1"}]
    commands._sqs = sender

    assert commands.stream_publisher(stream_event(command), None) == {
        "batchItemFailures": [{"itemIdentifier": "stream-1"}]}
    assert table.get_item(Key=keys.command("casa-01", command["command_id"]))["Item"]["publish_state"] == "PENDING"

    assert commands.stream_publisher(stream_event(command, "stream-2"), None) == {"batchItemFailures": []}
    stored = table.get_item(Key=keys.command("casa-01", command["command_id"]))["Item"]
    assert stored["publish_state"] == "PUBLISHED"
    assert sender.send_message.call_count == 2
    assert sender.send_message.call_args.kwargs["MessageGroupId"] == "casa-01"
    assert sender.send_message.call_args.kwargs["MessageDeduplicationId"] == command["command_id"]


def test_duplicate_command_delivery_reuses_one_durable_ledger_entry(command_aws):
    commands, table, _queue = command_aws
    token = str(uuid4())
    first = create(commands, token, {"kind": "RESTOCK", "lines": [{"sku": "SKU-MILK-001", "quantity": 2}]})
    duplicate = create(commands, token, {"lines": [{"quantity": 2, "sku": "SKU-MILK-001"}], "kind": "RESTOCK"})

    assert duplicate == first
    assert table.get_item(Key=keys.command("casa-01", token))["Item"]["request_hash"] == first["request_hash"]
    pointer = table.get_item(Key=keys.idempotency("casa-01", token))["Item"]
    assert pointer == {**keys.idempotency("casa-01", token), "command_id": token,
                       "request_hash": first["request_hash"]}


def test_conflicting_request_payload_is_rejected(command_aws):
    commands, table, _queue = command_aws
    token = str(uuid4())
    original = create(commands, token, {"kind": "SALE", "quantity": 1})

    with pytest.raises(commands.IdempotencyConflict):
        create(commands, token, {"kind": "SALE", "quantity": 2})
    assert table.get_item(Key=keys.command("casa-01", token))["Item"]["request_hash"] == original["request_hash"]


def test_terminal_result_is_reused_by_a_duplicate_request(command_aws):
    commands, _table, _queue = command_aws
    token = str(uuid4())
    request = {"kind": "QUESTION", "text": "stock summary"}
    create(commands, token, request)
    terminal = commands.update_command("casa-01", token, status="COMPLETED",
                                       result={"ok": True, "summary": "Stored result"})

    reused = create(commands, token, request)
    assert reused["status"] == "COMPLETED"
    assert reused["result"] == terminal["result"] == {"ok": True, "summary": "Stored result"}


def test_command_is_durable_before_any_queue_delivery(command_aws):
    commands, table, queue_url = command_aws
    token = str(uuid4())
    command = create(commands, token)

    stored = table.get_item(Key=keys.command("casa-01", token))["Item"]
    messages = boto3.client("sqs").receive_message(QueueUrl=queue_url, MaxNumberOfMessages=10).get("Messages", [])
    assert stored["command_id"] == command["command_id"]
    assert stored["status"] == "ACCEPTED" and stored["publish_state"] == "PENDING"
    assert messages == []
