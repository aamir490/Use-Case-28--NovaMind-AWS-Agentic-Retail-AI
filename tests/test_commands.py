"""Phase 04E durable command ledger and stream publisher contracts."""
import os
from unittest import mock
from uuid import uuid4

import boto3
import pytest
from botocore.exceptions import ClientError

from shared import keys


@pytest.fixture
def command_aws(aws):
    from commands import handler as commands

    commands._table = None
    commands._sqs = None
    os.environ["COMMAND_QUEUE_URL"] = aws["queue"]
    aws["table"].put_item(Item={**keys.membership("user-01", "casa-01"),
                                  "state": "ACTIVE", "role": "editor"})
    return commands, aws["table"], aws["queue"]


def create(commands, token, request=None):
    return commands.create_command(shop_id="casa-01", actor_sub="user-01", role="editor",
                                   idempotency_key=token, request=request or {"kind": "SALE", "sku": "SKU-MILK-001"})


def stream_event(command, event_id="stream-1"):
    return {"Records": [{"eventID": event_id, "eventName": "INSERT", "dynamodb": {"SequenceNumber": event_id, "NewImage": {
        "command_id": {"S": command["command_id"]}, "shop_id": {"S": command["shop_id"]},
        "status": {"S": command["status"]}, "publish_state": {"S": command["publish_state"]}}}}]}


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
    assert table.get_item(Key=keys.command("casa-01", first["command_id"]))["Item"]["request_hash"] == first["request_hash"]
    pointer = table.get_item(Key=keys.idempotency("casa-01", token, "user-01"))["Item"]
    assert pointer == {**keys.idempotency("casa-01", token, "user-01"), "command_id": first["command_id"],
                       "request_hash": first["request_hash"]}


def test_conflicting_request_payload_is_rejected(command_aws):
    commands, table, _queue = command_aws
    token = str(uuid4())
    original = create(commands, token, {"kind": "SALE", "quantity": 1})

    with pytest.raises(commands.IdempotencyConflict):
        create(commands, token, {"kind": "SALE", "quantity": 2})
    assert table.get_item(Key=keys.command("casa-01", original["command_id"]))["Item"]["request_hash"] == original["request_hash"]


def test_same_browser_key_from_different_actors_creates_distinct_commands(command_aws):
    commands, table, _queue = command_aws
    table.put_item(Item={**keys.membership("user-02", "casa-01"), "state": "ACTIVE", "role": "editor"})
    token = str(uuid4())
    first = create(commands, token)
    second = commands.create_command(shop_id="casa-01", actor_sub="user-02", role="editor",
                                     idempotency_key=token, request={"kind": "SALE", "quantity": 1})
    assert first["command_id"] != second["command_id"]
    assert table.get_item(Key=keys.idempotency("casa-01", token, "user-01"))["Item"]["command_id"] == first["command_id"]
    assert table.get_item(Key=keys.idempotency("casa-01", token, "user-02"))["Item"]["command_id"] == second["command_id"]


def test_terminal_result_is_reused_by_a_duplicate_request(command_aws):
    commands, _table, _queue = command_aws
    token = str(uuid4())
    request = {"kind": "QUESTION", "text": "stock summary"}
    command = create(commands, token, request)
    terminal = commands.update_command("casa-01", command["command_id"], status="COMPLETED",
                                       result={"ok": True, "summary": "Stored result"})

    reused = create(commands, token, request)
    assert reused["status"] == "COMPLETED"
    assert reused["result"] == terminal["result"] == {"ok": True, "summary": "Stored result"}


def test_command_is_durable_before_any_queue_delivery(command_aws):
    commands, table, queue_url = command_aws
    token = str(uuid4())
    command = create(commands, token)

    stored = table.get_item(Key=keys.command("casa-01", command["command_id"]))["Item"]
    messages = boto3.client("sqs").receive_message(QueueUrl=queue_url, MaxNumberOfMessages=10).get("Messages", [])
    assert stored["command_id"] == command["command_id"]
    assert stored["status"] == "ACCEPTED" and stored["publish_state"] == "PENDING"
    assert messages == []


def test_concurrent_claim_is_rejected_and_expired_lease_advances_epoch(command_aws):
    commands, table, _queue = command_aws
    token = str(uuid4())
    command = create(commands, token)
    table.update_item(Key=keys.command("casa-01", command["command_id"]),
                      UpdateExpression="SET publish_state=:published",
                      ExpressionAttributeValues={":published": "PUBLISHED"})

    first = commands.acquire_lease("casa-01", command["command_id"], now="2026-12-01T10:00:00Z", lease_seconds=60)
    with pytest.raises(ClientError):
        commands.acquire_lease("casa-01", command["command_id"], now="2026-12-01T10:00:30Z", lease_seconds=60)
    second = commands.acquire_lease("casa-01", command["command_id"], now="2026-12-01T10:01:01Z", lease_seconds=60)
    assert (first["lease_epoch"], second["lease_epoch"]) == (1, 2)


def test_terminal_update_rejects_stale_worker_and_preserves_result(command_aws):
    commands, table, _queue = command_aws
    token = str(uuid4())
    command = create(commands, token)
    table.update_item(Key=keys.command("casa-01", command["command_id"]), UpdateExpression="SET publish_state=:published",
                      ExpressionAttributeValues={":published": "PUBLISHED"})
    lease = commands.acquire_lease("casa-01", command["command_id"], now="2026-12-01T10:00:00Z", lease_seconds=120)

    with pytest.raises(ClientError):
        commands.update_command("casa-01", command["command_id"], status="COMPLETED", result={"ok": False},
                                lease_epoch=lease["lease_epoch"] - 1, now="2026-12-01T10:01:00Z")
    completed = commands.update_command("casa-01", command["command_id"], status="COMPLETED", result={"ok": True},
                                        lease_epoch=lease["lease_epoch"], now="2026-12-01T10:01:00Z")
    with pytest.raises(ClientError):
        commands.update_command("casa-01", command["command_id"], status="FAILED", result={"ok": False},
                                lease_epoch=lease["lease_epoch"], now="2026-12-01T10:01:01Z")
    assert completed["result"] == table.get_item(Key=keys.command("casa-01", command["command_id"]))["Item"]["result"] == {"ok": True}


@pytest.fixture
def reconciliation_aws(aws):
    from commands import handler as commands

    table = boto3.resource("dynamodb").create_table(
        TableName="command-reconciliation", BillingMode="PAY_PER_REQUEST",
        KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
        AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}, {"AttributeName": "sk", "AttributeType": "S"},
                              {"AttributeName": "GSI1PK", "AttributeType": "S"}, {"AttributeName": "GSI1SK", "AttributeType": "S"}],
        GlobalSecondaryIndexes=[{"IndexName": commands.COMMAND_STATE_INDEX,
                                 "KeySchema": [{"AttributeName": "GSI1PK", "KeyType": "HASH"},
                                               {"AttributeName": "GSI1SK", "KeyType": "RANGE"}],
                                 "Projection": {"ProjectionType": "ALL"}}])
    commands._table = table
    commands._sqs = mock.Mock()
    os.environ["COMMAND_QUEUE_URL"] = aws["queue"]
    return commands, table


def test_reconciler_recovers_stream_expiry_once(reconciliation_aws):
    commands, table = reconciliation_aws
    token = str(uuid4())
    table.put_item(Item={**keys.command("casa-01", token), "shop_id": "casa-01", "command_id": token,
                         "status": "ACCEPTED", "publish_state": "PENDING", "reconcile_attempts": 0,
                         "GSI1PK": "RECON#PUBLISH", "GSI1SK": f"2026-12-01T09:00:00Z#{token}"})

    assert commands.reconcile({"now": "2026-12-01T10:00:00Z"}, None) == {"recovered": 1, "exhausted": 0}
    assert commands.reconcile({"now": "2026-12-01T10:05:00Z"}, None) == {"recovered": 0, "exhausted": 0}
    stored = table.get_item(Key=keys.command("casa-01", token))["Item"]
    assert stored["publish_state"] == "PUBLISHED" and stored["GSI1PK"] == "RECON#DISPATCH"
    assert commands._sqs.send_message.call_count == 1


def test_reconciler_bounds_failures_and_protects_terminal_state(reconciliation_aws):
    commands, table = reconciliation_aws
    token = str(uuid4())
    table.put_item(Item={**keys.command("casa-01", token), "shop_id": "casa-01", "command_id": token,
                         "status": "PROCESSING", "publish_state": "PUBLISHED", "lease_epoch": 3,
                         "reconcile_attempts": commands.MAX_RECONCILE_ATTEMPTS - 1,
                         "GSI1PK": "RECON#LEASE", "GSI1SK": f"2026-12-01T09:00:00Z#{token}"})
    commands._sqs.send_message.side_effect = RuntimeError("queue unavailable")

    assert commands.reconcile({"now": "2026-12-01T10:00:00Z"}, None) == {"recovered": 0, "exhausted": 1}
    stored = table.get_item(Key=keys.command("casa-01", token))["Item"]
    assert stored["status"] == "FAILED" and stored["result"]["error"] == "RECONCILIATION_EXHAUSTED"
    assert "GSI1PK" not in stored


def test_stream_publisher_ignores_published_updates_and_duplicate_images(command_aws):
    commands, table, _ = command_aws
    command = create(commands, str(uuid4()))
    sender = mock.Mock()
    commands._sqs = sender
    assert commands.stream_publisher(stream_event(command), None) == {"batchItemFailures": []}
    assert commands.stream_publisher(stream_event(command), None) == {"batchItemFailures": []}
    stored = commands.get_command("casa-01", command["command_id"])
    event = stream_event(stored)
    event["Records"][0]["eventName"] = "MODIFY"
    assert commands.stream_publisher(event, None) == {"batchItemFailures": []}
    assert sender.send_message.call_count == 1


def test_reconciler_retries_published_but_unclaimed_command(reconciliation_aws):
    commands, table = reconciliation_aws
    token = str(uuid4())
    table.put_item(Item={**keys.command("casa-01", token), "shop_id": "casa-01", "command_id": token,
                         "status": "ACCEPTED", "publish_state": "PUBLISHED", "reconcile_attempts": 0,
                         "GSI1PK": "RECON#DISPATCH", "GSI1SK": f"2026-12-01T09:00:00Z#{token}"})
    assert commands.reconcile({"now": "2026-12-01T10:00:00Z"}, None) == {"recovered": 1, "exhausted": 0}
    assert commands.reconcile({"now": "2026-12-01T10:05:00Z"}, None) == {"recovered": 0, "exhausted": 0}
    assert commands._sqs.send_message.call_count == 1
