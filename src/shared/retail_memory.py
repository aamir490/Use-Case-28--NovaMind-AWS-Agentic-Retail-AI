"""Opt-in AgentCore Memory: curated presentation preferences, never retail facts."""
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone

import boto3
from botocore.config import Config

from shared.auth import authorize_shop

RETENTION_DAYS = 7
MAX_PAGES = 5
ALLOWED = {"language": frozenset({"en", "hi", "mr"}),
           "detail": frozenset({"brief", "standard", "detailed"})}
_client = None


def enabled():
    return bool(os.environ.get("RETAIL_MEMORY_ID"))


def client():
    global _client
    if _client is None:
        _client = boto3.client("bedrock-agentcore", config=Config(
            connect_timeout=2, read_timeout=3, retries={"total_max_attempts": 1}))
    return _client


def validate_preferences(value):
    if not isinstance(value, dict) or set(value) - ALLOWED.keys():
        raise ValueError("unsupported preference")
    for key, item in value.items():
        if not isinstance(item, str) or item not in ALLOWED[key]:
            raise ValueError("unsupported preference value")
    return dict(value)


def _scope(table, actor, shop):
    authorize_shop(table, actor, shop, "inventory.read")
    # JSON encoding avoids delimiter collisions. Neither ID is model-controlled.
    identity = hashlib.sha256(json.dumps([shop, actor], separators=(",", ":")).encode()).hexdigest()
    if not enabled():
        raise RuntimeError("memory disabled")
    return {"memoryId": os.environ["RETAIL_MEMORY_ID"],
            "actorId": "retail-" + identity, "sessionId": "preferences-v1"}


def save_preferences(table, actor, shop, value):
    scope = _scope(table, actor, shop)
    prefs = validate_preferences(value)
    # Explicit snapshots only. No prompt, answer, SKU, price, or token is stored.
    client().create_event(**scope, eventTimestamp=datetime.now(timezone.utc), extractionMode="SKIP",
                          payload=[{"conversational": {"role": "USER", "content": {
                              "text": json.dumps({"schema": "retail-preferences-v1", "preferences": prefs}, sort_keys=True)}}}])
    return prefs


def read_preferences(table, actor, shop):
    scope = _scope(table, actor, shop)
    now = datetime.now(timezone.utc)
    latest = None
    cursor = None
    for _ in range(MAX_PAGES):
        args = {**scope, "includePayloads": True, "maxResults": 20}
        if cursor:
            args["nextToken"] = cursor
        page = client().list_events(**args)
        for event in page.get("events", []):
            # Defense in depth: ignore any record outside the requested scope.
            if any(event.get(k) != v for k, v in scope.items()):
                continue
            at = event.get("eventTimestamp")
            if not isinstance(at, datetime) or at.tzinfo is None or not now - timedelta(days=RETENTION_DAYS) <= at <= now:
                continue
            if latest is None or (at, event.get("eventId", "")) > (latest[0], latest[1]):
                latest = (at, event.get("eventId", ""), event)
        cursor = page.get("nextToken")
        if not cursor:
            break
    else:
        # Never fall back to an older preference if the list is incomplete.
        raise RuntimeError("memory history exceeds safe read limit")
    if latest is None:
        return {}
    try:
        payload = latest[2]["payload"]
        if len(payload) != 1:
            return {}
        value = json.loads(payload[0]["conversational"]["content"]["text"])
        if set(value) != {"schema", "preferences"} or value["schema"] != "retail-preferences-v1":
            return {}
        return validate_preferences(value["preferences"])
    except (KeyError, IndexError, TypeError, ValueError):
        return {}
