"""Durable command ledger API primitives; HTTP routes are added with auth integration."""
import hashlib
import json
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from shared import keys
from shared.auth import AuthorizationDenied, authorize_shop
from shared.mutations import proposal as normalized_proposal
from shared.mutations import proposal_hash

_table = None
_sqs = None
COMMAND_STATE_INDEX = "CommandStateIndex"
MAX_RECONCILE_ATTEMPTS = 5
LEASE_SECONDS = 120
CONFIRMATION_SECONDS = 15 * 60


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


class ConfirmationRejected(ValueError):
    pass


def _request_permission(request: dict) -> str:
    kind = request.get("kind")
    if kind in {"SALE", "RESTOCK", "COUNT_ADJUSTMENT"}:
        return "inventory.write"
    if kind in {"QUESTION", "QUERY", "READ"}:
        return "inventory.read"
    raise AuthorizationDenied("unsupported command kind")


def canonical_request(request: dict) -> tuple[dict, str]:
    if not isinstance(request, dict):
        raise ValueError("request must be an object")
    encoded = json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    normalized = json.loads(encoded, parse_float=Decimal)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return normalized, digest


def _timestamp(value: str | None = None) -> tuple[datetime, str]:
    moment = datetime.fromisoformat(value.replace("Z", "+00:00")) if value else datetime.now(timezone.utc)
    if moment.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    moment = moment.astimezone(timezone.utc)
    return moment, moment.isoformat().replace("+00:00", "Z")


def create_command(*, shop_id: str, actor_sub: str, role: str, idempotency_key: str,
                   request: dict, command_id: str | None = None,
                   await_confirmation: bool = False) -> dict:
    """Conditionally persist before handoff; auth must validate supplied identity upstream."""
    if not re.fullmatch(r"[a-z0-9-]{1,40}", shop_id or ""):
        raise ValueError("invalid shop_id")
    try:
        token = uuid.UUID(idempotency_key)
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Idempotency-Key must be a UUID") from None
    if str(token) != idempotency_key:
        raise ValueError("Idempotency-Key must be canonical UUID")
    # The browser idempotency key is actor-scoped and must never double as a
    # DynamoDB transaction token or command primary key.  Two users may choose
    # the same UUID concurrently without sharing a command or transaction.
    command_id = command_id or str(uuid.uuid4())
    try:
        if str(uuid.UUID(command_id)) != command_id:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise ValueError("command_id must be canonical UUID") from None
    normalized, request_hash = canonical_request(request)
    membership = authorize_shop(table(), actor_sub, shop_id, _request_permission(normalized))
    key = keys.command(shop_id, command_id)
    idempotency = keys.idempotency(shop_id, idempotency_key, actor_sub)
    moment, now = _timestamp()
    status = "AWAITING_CONFIRMATION" if await_confirmation else "ACCEPTED"
    publish_state = "NOT_REQUESTED" if await_confirmation else "PENDING"
    item = {**key, "command_id": command_id, "shop_id": shop_id, "actor_sub": actor_sub, "role": membership.role,
            "request": normalized, "request_hash": request_hash, "status": status,
            "publish_state": publish_state, "publish_attempts": 0, "lease_epoch": 0,
            "created_at": now, "updated_at": now, "result": None}
    if await_confirmation:
        preview = normalized_proposal(normalized.get("kind"), normalized.get("lines"))
        expires_at = (moment + timedelta(seconds=CONFIRMATION_SECONDS)).isoformat().replace("+00:00", "Z")
        item.update({"proposal": preview,
                     "proposal_hash": proposal_hash(shop_id=shop_id, actor_sub=actor_sub, command_id=command_id,
                                                    proposal=preview, expires_at=expires_at),
                     "confirmation_expires_at": expires_at})
    if not await_confirmation:
        item.update({"GSI1PK": "RECON#PUBLISH", "GSI1SK": f"{now}#{command_id}", "next_attempt_at": now})
    idem_item = {**idempotency, "command_id": command_id, "request_hash": request_hash}
    try:
        table().meta.client.transact_write_items(TransactItems=[
            {"ConditionCheck": {"TableName": table().name, "Key": keys.membership(actor_sub, shop_id),
                                "ConditionExpression": "#state=:active AND #role=:role",
                                "ExpressionAttributeNames": {"#state": "state", "#role": "role"},
                                "ExpressionAttributeValues": {":active": "ACTIVE", ":role": membership.role}}},
            {"Put": {"TableName": table().name, "Item": item,
                      "ConditionExpression": "attribute_not_exists(pk)"}},
            {"Put": {"TableName": table().name, "Item": idem_item,
                      "ConditionExpression": "attribute_not_exists(pk)"}},
        ])
        return item
    except table().meta.client.exceptions.TransactionCanceledException:
        prior = table().get_item(Key=idempotency, ConsistentRead=True).get("Item")
        if prior:
            if prior.get("request_hash") != request_hash:
                raise IdempotencyConflict("Idempotency-Key reused with a different request") from None
            existing = table().get_item(Key=keys.command(shop_id, prior["command_id"]), ConsistentRead=True).get("Item")
            if existing and existing.get("actor_sub") == actor_sub:
                return existing
        raise


def confirm_command(shop_id: str, command_id: str, actor_sub: str, supplied_proposal_hash: str,
                    *, now: str | None = None) -> dict:
    """Consume one immutable, actor-bound proposal and make it publishable."""
    if not isinstance(supplied_proposal_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", supplied_proposal_hash):
        raise ConfirmationRejected("invalid proposal hash")
    membership = authorize_shop(table(), actor_sub, shop_id, "inventory.write")
    _, now_text = _timestamp(now)
    key = keys.command(shop_id, command_id)
    existing = table().get_item(Key=key, ConsistentRead=True).get("Item")
    if not existing or existing.get("actor_sub") != actor_sub or existing.get("proposal_hash") != supplied_proposal_hash:
        raise ConfirmationRejected("confirmation does not match command")
    if existing.get("status") in {"CONFIRMED", "PROCESSING", "COMPLETED", "FAILED"}:
        if existing.get("confirmed_proposal_hash") == supplied_proposal_hash:
            return existing
        raise ConfirmationRejected("confirmation does not match command")
    if existing.get("status") != "AWAITING_CONFIRMATION" or existing.get("confirmation_expires_at", "") < now_text:
        raise ConfirmationRejected("confirmation is no longer valid")
    try:
        table().meta.client.transact_write_items(TransactItems=[
            {"ConditionCheck": {"TableName": table().name, "Key": keys.membership(actor_sub, shop_id),
                                "ConditionExpression": "#state=:active AND #role IN (:owner,:editor)",
                                "ExpressionAttributeNames": {"#state": "state", "#role": "role"},
                                "ExpressionAttributeValues": {":active": "ACTIVE", ":owner": "owner", ":editor": "editor"}}},
            {"Update": {"TableName": table().name, "Key": key,
                        "UpdateExpression": ("SET #status=:confirmed, publish_state=:pending, confirmed_proposal_hash=:hash, "
                                             "confirmed_at=:now, updated_at=:now, next_attempt_at=:now, GSI1PK=:publish, GSI1SK=:sort"),
                        "ConditionExpression": ("#status=:awaiting AND actor_sub=:actor AND proposal_hash=:hash AND "
                                                "confirmation_expires_at>=:now AND publish_state=:not_requested"),
                        "ExpressionAttributeNames": {"#status": "status"},
                        "ExpressionAttributeValues": {":confirmed": "CONFIRMED", ":awaiting": "AWAITING_CONFIRMATION",
                                                      ":pending": "PENDING", ":not_requested": "NOT_REQUESTED",
                                                      ":actor": actor_sub, ":hash": supplied_proposal_hash, ":now": now_text,
                                                      ":publish": "RECON#PUBLISH", ":sort": f"{now_text}#{command_id}"}}},
        ])
    except table().meta.client.exceptions.TransactionCanceledException:
        existing = table().get_item(Key=key, ConsistentRead=True).get("Item")
        if existing and existing.get("actor_sub") == actor_sub and existing.get("status") in {"CONFIRMED", "PROCESSING", "COMPLETED", "FAILED"} and \
                existing.get("proposal_hash") == supplied_proposal_hash and existing.get("confirmed_proposal_hash") == supplied_proposal_hash:
            return existing
        raise ConfirmationRejected("confirmation is no longer valid") from None
    return table().get_item(Key=key, ConsistentRead=True)["Item"]


def acquire_lease(shop_id: str, command_id: str, *, now: str | None = None,
                  lease_seconds: int = LEASE_SECONDS) -> dict:
    moment, now_text = _timestamp(now)
    expires = (moment + timedelta(seconds=lease_seconds)).isoformat().replace("+00:00", "Z")
    return table().update_item(
        Key=keys.command(shop_id, command_id),
        UpdateExpression=("SET #status=:processing, lease_epoch=if_not_exists(lease_epoch,:zero)+:one, "
                          "lease_expires_at=:expires, attempt_count=if_not_exists(attempt_count,:zero)+:one, "
                          "updated_at=:now, GSI1PK=:lease, GSI1SK=:lease_key, execution_token=:token"),
        ConditionExpression=("attribute_exists(pk) AND publish_state=:published AND "
                             "(#status IN (:accepted,:confirmed) OR (#status=:processing AND lease_expires_at<:now))"),
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={":processing": "PROCESSING", ":accepted": "ACCEPTED", ":confirmed": "CONFIRMED",
                                   ":published": "PUBLISHED", ":zero": 0, ":one": 1,
                                   ":expires": expires, ":now": now_text, ":lease": "RECON#LEASE",
                                   ":lease_key": f"{expires}#{command_id}", ":token": secrets.token_hex(32)},
        ReturnValues="ALL_NEW")["Attributes"]


def update_command(shop_id: str, command_id: str, *, status: str, result=None, error_code=None,
                   lease_epoch: int | None = None, now: str | None = None) -> dict:
    if status not in {"PROCESSING", "AWAITING_CONFIRMATION", "COMPLETED", "FAILED"}:
        raise ValueError("invalid command status")
    _, now_text = _timestamp(now)
    names = {"#status": "status", "#updated": "updated_at"}
    values = {":status": status, ":updated": now_text}
    setters = ["#status=:status", "#updated=:updated"]
    remove = ""
    if status in {"COMPLETED", "FAILED"}:
        values[":result"] = result
        names["#result"] = "result"
        setters.append("#result=:result")
        if error_code is not None:
            values[":error"] = error_code
            names["#error"] = "error_code"
            setters.append("#error=:error")
        remove = " REMOVE GSI1PK, GSI1SK, execution_token"
    if status in {"COMPLETED", "FAILED"} and lease_epoch is not None:
        condition = "attribute_exists(pk) AND #status=:processing AND lease_epoch=:epoch AND lease_expires_at>=:now"
        values.update({":processing": "PROCESSING", ":epoch": lease_epoch, ":now": now_text})
    elif status in {"COMPLETED", "FAILED"}:
        condition = "attribute_exists(pk) AND #status IN (:accepted,:processing,:awaiting)"
        values.update({":accepted": "ACCEPTED", ":processing": "PROCESSING", ":awaiting": "AWAITING_CONFIRMATION"})
    else:
        condition = "attribute_exists(pk)"
    return table().update_item(Key=keys.command(shop_id, command_id),
                               UpdateExpression="SET " + ", ".join(setters) + remove,
                               ConditionExpression=condition, ExpressionAttributeNames=names,
                               ExpressionAttributeValues=values, ReturnValues="ALL_NEW")["Attributes"]


def get_command(shop_id: str, command_id: str) -> dict | None:
    return table().get_item(Key=keys.command(shop_id, command_id), ConsistentRead=True).get("Item")


def _send_command(shop_id: str, command_id: str) -> None:
    sqs().send_message(QueueUrl=os.environ["COMMAND_QUEUE_URL"],
                       MessageBody=json.dumps({"shop_id": shop_id, "command_id": command_id}),
                       MessageGroupId=shop_id, MessageDeduplicationId=command_id)


def _due_commands(bucket: str, now_text: str) -> list[dict]:
    items = []
    start = None
    while True:
        kwargs = {"IndexName": COMMAND_STATE_INDEX,
                  "KeyConditionExpression": Key("GSI1PK").eq(bucket) & Key("GSI1SK").lte(f"{now_text}#￿")}
        if start:
            kwargs["ExclusiveStartKey"] = start
        page = table().query(**kwargs)
        items.extend(page.get("Items", []))
        start = page.get("LastEvaluatedKey")
        if not start:
            return items


def _conditional(error):
    return error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"


def _publish(item, moment, now_text):
    """Keep a recovery record until a worker claims the command."""
    if item.get("status") not in {"ACCEPTED", "CONFIRMED"} or item.get("publish_state") != "PENDING":
        return False
    _send_command(item["shop_id"], item["command_id"])
    due = (moment + timedelta(minutes=6)).isoformat().replace("+00:00", "Z")
    table().update_item(
        Key=keys.command(item["shop_id"], item["command_id"]),
        UpdateExpression=("SET publish_state=:published, published_at=:now, GSI1PK=:dispatch, "
                          "GSI1SK=:sort, next_attempt_at=:due, reconcile_attempts=:zero"),
        ConditionExpression="publish_state=:pending AND #status IN (:accepted,:confirmed)",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={":published": "PUBLISHED", ":pending": "PENDING", ":now": now_text,
                                   ":accepted": "ACCEPTED", ":confirmed": "CONFIRMED",
                                   ":dispatch": "RECON#DISPATCH", ":sort": f"{due}#{item['command_id']}",
                                   ":due": due, ":zero": 0})
    return True


def _reschedule_or_fail(item, moment, now_text, *, sent=False):
    attempts = int(item.get("reconcile_attempts", 0)) + 1
    key = keys.command(item["shop_id"], item["command_id"])
    # Reject stale GSI snapshots if a worker has claimed/completed the command.
    condition = "#status=:old AND GSI1PK=:bucket AND GSI1SK=:old_sort"
    values = {":old": item["status"], ":bucket": item["GSI1PK"], ":old_sort": item["GSI1SK"],
              ":attempts": attempts, ":now": now_text}
    if attempts >= MAX_RECONCILE_ATTEMPTS and not sent:
        values.update({":failed": "FAILED", ":result": {"ok": False, "error": "RECONCILIATION_EXHAUSTED"}})
        table().update_item(Key=key, ConditionExpression=condition,
                            UpdateExpression="SET #status=:failed, #result=:result, reconcile_attempts=:attempts, updated_at=:now REMOVE GSI1PK, GSI1SK, execution_token",
                            ExpressionAttributeNames={"#status": "status", "#result": "result"},
                            ExpressionAttributeValues=values)
        return False
    delay = max(360, min(60 * (2 ** min(attempts, 5)), 900))
    next_at = (moment + timedelta(seconds=delay)).isoformat().replace("+00:00", "Z")
    values.update({":next": next_at, ":sort": f"{next_at}#{item['command_id']}"})
    table().update_item(Key=key, ConditionExpression=condition,
                        UpdateExpression="SET reconcile_attempts=:attempts, next_attempt_at=:next, GSI1SK=:sort, updated_at=:now",
                        ExpressionAttributeNames={"#status": "status"}, ExpressionAttributeValues=values)
    return True


def reconcile(event, context):
    """Recover unpublished, unclaimed and lease-expired commands."""
    moment, now_text = _timestamp((event or {}).get("now"))
    recovered = exhausted = 0
    for bucket in ("RECON#PUBLISH", "RECON#DISPATCH", "RECON#LEASE"):
        for snapshot in _due_commands(bucket, now_text):
            item = get_command(snapshot["shop_id"], snapshot["command_id"])
            if not item or item.get("GSI1PK") != bucket or item.get("GSI1SK") != snapshot["GSI1SK"]:
                continue
            if item.get("status") in {"COMPLETED", "FAILED", "AWAITING_CONFIRMATION"}:
                continue
            try:
                if int(item.get("reconcile_attempts", 0)) >= MAX_RECONCILE_ATTEMPTS:
                    if not _reschedule_or_fail(item, moment, now_text):
                        exhausted += 1
                elif bucket == "RECON#PUBLISH":
                    recovered += int(_publish(item, moment, now_text))
                else:
                    _send_command(item["shop_id"], item["command_id"])
                    _reschedule_or_fail(item, moment, now_text, sent=True)
                    recovered += 1
            except Exception as error:
                if isinstance(error, ClientError) and _conditional(error):
                    continue
                try:
                    if not _reschedule_or_fail(item, moment, now_text):
                        exhausted += 1
                except ClientError as conflict:
                    if not _conditional(conflict):
                        raise
    return {"recovered": recovered, "exhausted": exhausted}


def stream_publisher(event, context):
    """Only pending command images are publishable; use the stream sequence number on retry."""
    for record in event.get("Records", []):
        if record.get("eventName") not in {"INSERT", "MODIFY"}:
            continue
        stream = record.get("dynamodb", {})
        image = stream.get("NewImage") or {}
        if image.get("status", {}).get("S") not in {"ACCEPTED", "CONFIRMED"}:
            continue
        if image.get("publish_state", {}).get("S") != "PENDING":
            continue
        if not image.get("command_id", {}).get("S") or not image.get("shop_id", {}).get("S"):
            continue
        try:
            item = get_command(image["shop_id"]["S"], image["command_id"]["S"])
            if item:
                moment, now_text = _timestamp()
                _publish(item, moment, now_text)
        except Exception as error:
            if isinstance(error, ClientError) and _conditional(error):
                continue
            # Lambda expects the DynamoDB sequence number, not eventID.
            return {"batchItemFailures": [{"itemIdentifier": stream["SequenceNumber"]}]}
    return {"batchItemFailures": []}
