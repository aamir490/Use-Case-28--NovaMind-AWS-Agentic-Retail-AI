"""Dispatcher Lambda: reads the FIFO queue and handles each shop's messages in order.

For every inbound message:
  1. ask the agent on AgentCore Runtime what the owner meant (text messages only)
  2. store the message + what was understood + the reply under its shop (the event log the ML part learns from later)
  3. send the reply on WhatsApp, then mark it sent
A redelivered message never runs twice: an item that exists is not re-asked, a reply marked sent is not re-sent.
Failures are reported per message (partial batch response); after 3 tries a message goes to the DLQ.
"""
import hashlib
import json
import logging
import os
import time
import urllib.request
from datetime import datetime, timezone

import boto3

from shared import keys

log = logging.getLogger()
log.setLevel(logging.INFO)
GRAPH = "https://graph.facebook.com/v27.0"           # same version as the webhook subscription in the Meta app
_table = _agent = _secrets = None
_secret_cache: dict = {}


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table


def access_token() -> str | None:
    """WhatsApp Cloud API token from Secrets Manager (cached 5 min); None until a Meta app is connected."""
    global _secrets
    if not os.environ.get("SECRET_ID"):
        return None
    if not _secret_cache or time.time() - _secret_cache["at"] > 300:
        _secrets = _secrets or boto3.client("secretsmanager")
        raw = _secrets.get_secret_value(SecretId=os.environ["SECRET_ID"])["SecretString"]
        _secret_cache.update(value=json.loads(raw), at=time.time())
    token = _secret_cache["value"].get("access_token", "")
    return token if token and token != "set-me" else None


def ask_agent(shop_id: str, sender: str, text: str, message_id: str = "", at: str = "") -> dict:
    """One message to the agent, with the trusted shop and message ids (the agent's tools may only touch these).
    Same session id per shop + sender, so a warm session is reused."""
    global _agent
    _agent = _agent or boto3.client("bedrock-agentcore")
    session = hashlib.sha256(f"{shop_id}:{sender}".encode()).hexdigest()       # 64 chars, no phone number in it
    r = _agent.invoke_agent_runtime(agentRuntimeArn=os.environ["AGENT_RUNTIME_ARN"], runtimeSessionId=session,
                                    payload=json.dumps({"text": text, "shop_id": shop_id, "message_id": message_id, "at": at}).encode())
    return json.loads(r["response"].read())


def send_whatsapp(phone_number_id: str, to: str, body: str, reply_to: str, token: str) -> None:
    req = urllib.request.Request(
        f"{GRAPH}/{phone_number_id}/messages", method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        data=json.dumps({"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": body},
                         "context": {"message_id": reply_to}}).encode())
    with urllib.request.urlopen(req, timeout=10) as r:                  # raises on 4xx/5xx -> retried, then DLQ
        r.read()


def key_for(item: dict) -> dict:
    msg = item["message"]
    ts = int(msg.get("timestamp", "0")) or int(datetime.now(timezone.utc).timestamp())
    iso = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return keys.message(item["shop_id"], iso, msg["id"])


def handle(item: dict) -> None:
    msg, key = item["message"], key_for(item)
    saved = table().get_item(Key=key).get("Item")
    if saved is None:
        text = (msg.get("text") or {}).get("body", "")
        at = key["sk"].split("#")[1]                       # message time (ISO, from WhatsApp's timestamp)
        understood = ask_agent(item["shop_id"], msg.get("from", ""), text, msg["id"], at) if text.strip() else None
        saved = {**key, "shop_id": item["shop_id"], "from": msg.get("from", ""), "type": msg.get("type", ""),
                 "text": text, "raw": json.dumps(msg),
                 "understood": json.dumps(understood, ensure_ascii=False) if understood else "",
                 "intent": (understood or {}).get("intent", "none"),
                 "reply": (understood or {}).get("reply", ""),
                 "reply_status": "pending" if (understood or {}).get("reply") else "none"}
        try:
            table().put_item(Item=saved, ConditionExpression="attribute_not_exists(pk)")
        except table().meta.client.exceptions.ConditionalCheckFailedException:
            return                                         # stored by an earlier delivery in the meantime
    if saved.get("reply_status") != "pending":
        return                                             # already sent, or nothing to say
    token = access_token()
    if token is None:
        status = "no_token"                                # Meta app not connected yet: the reply is kept, not sent
    else:
        send_whatsapp(item["phone_number_id"], msg["from"], saved["reply"], msg["id"], token)
        status = "sent"
    table().update_item(Key=key, UpdateExpression="SET reply_status = :s", ExpressionAttributeValues={":s": status})


def handler(event, context):
    records = event.get("Records", [])
    for n, record in enumerate(records):
        try:
            handle(json.loads(record["body"]))
        except Exception:                                  # noqa: BLE001  report, retry, then DLQ
            log.exception("failed %s", record.get("messageId"))
            # FIFO: this message AND everything after it go back to the queue, so order is kept
            return {"batchItemFailures": [{"itemIdentifier": r["messageId"]} for r in records[n:]]}
    return {"batchItemFailures": []}


def _ask_retail(command):
    """Only the dispatcher supplies execution context; the queue body carries IDs only."""
    global _agent
    _agent = _agent or boto3.client("bedrock-agentcore")
    session = hashlib.sha256(
        f"retail-v5:{command['shop_id']}:{command['actor_sub']}".encode()
    ).hexdigest()
    payload = {"mode": "retail_question", "text": command["request"]["text"],
               "shop_id": command["shop_id"], "command_id": command["command_id"],
               "lease_epoch": str(command["lease_epoch"]), "execution_token": command["execution_token"]}
    from shared import retail_memory
    if retail_memory.enabled():
        try:
            from commands import handler as commands
            payload["preferences"] = retail_memory.read_preferences(
                commands.table(), command["actor_sub"], command["shop_id"])
        except Exception:
            # Memory is optional. Never use stale cached data or log its contents.
            log.warning("retail preference lookup unavailable")
    response = _agent.invoke_agent_runtime(agentRuntimeArn=os.environ["AGENT_RUNTIME_ARN"],
                                           runtimeSessionId=session, contentType="application/json",
                                           accept="application/json", payload=json.dumps(payload).encode())
    result = json.loads(response["response"].read())

    if result == {"error": "AI_RESPONSE_INCOMPLETE"}:
        return result

    if not isinstance(result, dict) or not isinstance(result.get("reply"), str) or not result["reply"].strip():
        raise ValueError("invalid agent response")
    return {"reply": result["reply"].replace(command["execution_token"], "[redacted]")[:4000]}


def handle_command(item):
    from uuid import UUID
    from botocore.exceptions import ClientError
    from commands import handler as commands
    from shared.auth import AuthorizationDenied, authorize_shop
    from shared.catalog import validate_shop_id
    from shared.mutations import MUTATION_KINDS
    from tools import handler as tools

    if not isinstance(item, dict) or set(item) != {"shop_id", "command_id"}:
        raise ValueError("invalid queue envelope")
    shop = validate_shop_id(item["shop_id"])
    command_id = item["command_id"]
    if not isinstance(command_id, str) or str(UUID(command_id)) != command_id:
        raise ValueError("invalid command id")
    existing = commands.get_command(shop, command_id)
    if not existing:
        raise ValueError("unknown command")
    if existing["status"] in {"COMPLETED", "FAILED", "AWAITING_CONFIRMATION"}:
        return
    try:
        command = commands.acquire_lease(shop, command_id)
    except ClientError as error:
        latest = commands.get_command(shop, command_id)
        if error.response["Error"]["Code"] == "ConditionalCheckFailedException" and latest and latest["status"] in {"COMPLETED", "FAILED"}:
            return
        raise
    epoch = int(command["lease_epoch"])
    try:
        kind = command["request"]["kind"]
        if kind in MUTATION_KINDS:
            authorize_shop(commands.table(), command["actor_sub"], shop, "inventory.write")
            preview = command.get("proposal")
            if not preview or not command.get("confirmed_at"):
                raise tools.ConfirmationRequiredError("unconfirmed command")
            # Deterministic execution: the LLM never chooses quantities, actor or mutation.
            tools.apply_inventory_movement({"shop_id": shop, "command_id": command_id,
                                            "kind": preview["kind"], "lines": preview["lines"],
                                            "occurred_at": command["confirmed_at"], "lease_epoch": epoch})
        elif kind == "QUESTION":
            authorize_shop(commands.table(), command["actor_sub"], shop, "inventory.read")
            result = _ask_retail(command)
            authorize_shop(commands.table(), command["actor_sub"], shop, "inventory.read")
            if result == {"error": "AI_RESPONSE_INCOMPLETE"}:
                commands.update_command(
                    shop, command_id,
                    status="FAILED",
                    result={"ok": False, "error": "AI_RESPONSE_INCOMPLETE"},
                    error_code="AI_RESPONSE_INCOMPLETE",
                    lease_epoch=epoch
                )
                return

            commands.update_command(shop, command_id, status="COMPLETED", result=result, lease_epoch=epoch)
        else:
            raise ValueError("unsupported command")
    except tools.StaleLeaseError:
        raise
    except (AuthorizationDenied, tools.ConfirmationRequiredError, tools.InsufficientStockError) as error:
        code = ("FORBIDDEN" if isinstance(error, AuthorizationDenied) else
                "CONFIRMATION_REQUIRED" if isinstance(error, tools.ConfirmationRequiredError) else "INSUFFICIENT_STOCK")
        commands.update_command(shop, command_id, status="FAILED", result={"ok": False, "error": code},
                                error_code=code, lease_epoch=epoch)


def command_handler(event, context):
    """FIFO partial-batch retry preserves order; results are polled from DynamoDB."""
    records = event.get("Records", [])
    for index, record in enumerate(records):
        try:
            handle_command(json.loads(record["body"]))
        except Exception:
            # Never log request payload, tokens, model prompts or stack-local secrets.
            log.warning("retail command delivery failed: %s", record.get("messageId"))
            return {"batchItemFailures": [{"itemIdentifier": row["messageId"]} for row in records[index:]]}
    return {"batchItemFailures": []}
