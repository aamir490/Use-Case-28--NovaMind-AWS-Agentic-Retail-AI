"""Durable command ledger API primitives; HTTP routes are added with auth integration."""
import hashlib
import json
import os
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

from shared import keys

_table = None
_sqs = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table


def sqs():
    global _sqs
    if _sqs is None:
        _sqs = boto3.client("sqs")
    return _sqs


class IdempotencyConflict(ValueError):
    pass


def canonical_request(request: dict) -> tuple[dict, str]:
    if not isinstance(request, dict):
        raise ValueError("request must be an object")
    encoded = json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    normalized = json.loads(encoded, parse_float=Decimal)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return normalized, digest


def create_command(*, shop_id: str, actor_sub: str, role: str, idempotency_key: str,
                   request: dict, command_id: str | None = None) -> dict:
    """Conditionally persist before handoff; auth must validate supplied identity upstream."""
    if not re.fullmatch(r"[a-z0-9-]{1,40}", shop_id or ""):
        raise ValueError("invalid shop_id")
    if not actor_sub or role not in {"owner", "editor", "viewer"}:
        raise ValueError("invalid actor context")
    try:
        token = uuid.UUID(idempotency_key)
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Idempotency-Key must be a UUID") from None
    if str(token) != idempotency_key:
        raise ValueError("Idempotency-Key must be canonical UUID")
    command_id = command_id or idempotency_key
    try:
        if str(uuid.UUID(command_id)) != command_id:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise ValueError("command_id must be canonical UUID") from None
    normalized, request_hash = canonical_request(request)
    key = keys.command(shop_id, command_id)
    idempotency = keys.idempotency(shop_id, idempotency_key)
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    item = {**key, "command_id": command_id, "shop_id": shop_id, "actor_sub": actor_sub, "role": role,
            "request": normalized, "request_hash": request_hash, "status": "ACCEPTED",
            "publish_state": "PENDING", "created_at": now, "updated_at": now, "result": None}
    idem_item = {**idempotency, "command_id": command_id, "request_hash": request_hash}
    try:
        table().meta.client.transact_write_items(TransactItems=[
            {"Put": {"TableName": table().name, "Item": item,
                      "ConditionExpression": "attribute_not_exists(pk)"}},
            {"Put": {"TableName": table().name, "Item": idem_item,
                      "ConditionExpression": "attribute_not_exists(pk)"}},
        ], ClientRequestToken=command_id)
        return item
    except table().meta.client.exceptions.TransactionCanceledException:
        prior = table().get_item(Key=idempotency).get("Item")
        if prior:
            if prior.get("request_hash") != request_hash:
                raise IdempotencyConflict("Idempotency-Key reused with a different request") from None
            existing = table().get_item(Key=keys.command(shop_id, prior["command_id"])).get("Item")
            if existing:
                return existing
        raise


def update_command(shop_id: str, command_id: str, *, status: str, result=None, error_code=None) -> dict:
    if status not in {"PROCESSING", "AWAITING_CONFIRMATION", "COMPLETED", "FAILED"}:
        raise ValueError("invalid command status")
    names = {"#status": "status", "#updated": "updated_at"}
    values = {":status": status, ":updated": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
    setters = ["#status=:status", "#updated=:updated"]
    if status in {"COMPLETED", "FAILED"}:
        values[":result"] = result
        names["#result"] = "result"
        setters.append("#result=:result")
        if error_code is not None:
            values[":error"] = error_code
            names["#error"] = "error_code"
            setters.append("#error=:error")
    try:
        return table().update_item(Key=keys.command(shop_id, command_id),
                                   UpdateExpression="SET " + ", ".join(setters),
                                   ConditionExpression="attribute_exists(pk) AND #status IN (:accepted,:processing,:awaiting)" if status in {"COMPLETED", "FAILED"} else "attribute_exists(pk)",
                                   ExpressionAttributeNames=names,
                                   ExpressionAttributeValues={**values, ":accepted": "ACCEPTED", ":processing": "PROCESSING", ":awaiting": "AWAITING_CONFIRMATION"},
                                   ReturnValues="ALL_NEW")["Attributes"]
    except ClientError:
        # Do not overwrite terminal results; callers can read and reuse the stored outcome.
        raise


def get_command(shop_id: str, command_id: str) -> dict | None:
    return table().get_item(Key=keys.command(shop_id, command_id)).get("Item")


def stream_publisher(event, context):
    """Publish only new durable commands; acknowledgement is conditional after SQS accepts."""
    failures = []
    for record in event.get("Records", []):
        if record.get("eventName") != "INSERT":
            continue
        image = record.get("dynamodb", {}).get("NewImage") or {}
        if image.get("status", {}).get("S") != "ACCEPTED":
            continue
        command_id = image["command_id"]["S"]
        shop_id = image["shop_id"]["S"]
        try:
            sqs().send_message(QueueUrl=os.environ["COMMAND_QUEUE_URL"],
                               MessageBody=json.dumps({"shop_id": shop_id, "command_id": command_id}),
                               MessageGroupId=shop_id, MessageDeduplicationId=command_id)
            table().update_item(Key=keys.command(shop_id, command_id),
                                UpdateExpression="SET publish_state=:sent, published_at=:at",
                                ConditionExpression="publish_state=:pending",
                                ExpressionAttributeValues={":sent": "PUBLISHED", ":pending": "PENDING",
                                                           ":at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")})
        except Exception:
            failures.append({"itemIdentifier": record.get("eventID", "")})
    return {"batchItemFailures": failures}
