"""Canonical inventory mutation proposals shared by command and write paths."""
import hashlib
import json
from decimal import Decimal

from shared.catalog import CatalogContractError, validate_quantity, validate_sku

MUTATION_KINDS = frozenset({"SALE", "RESTOCK", "COUNT_ADJUSTMENT"})
MAX_MUTATION_LINES = 25


def normalize_mutation(kind: object, lines: object) -> tuple[str, tuple[dict, ...]]:
    if not isinstance(kind, str) or kind not in MUTATION_KINDS:
        raise ValueError("invalid inventory movement kind")
    if not isinstance(lines, list) or not lines or len(lines) > MAX_MUTATION_LINES:
        raise ValueError(f"lines must contain 1 to {MAX_MUTATION_LINES} entries")
    normalized: dict[str, Decimal] = {}
    for line in lines:
        if not isinstance(line, dict):
            raise ValueError("each movement line must be an object")
        try:
            sku = validate_sku(line["sku"])
            quantity = validate_quantity(line["quantity"], allow_zero=kind == "COUNT_ADJUSTMENT")
        except (CatalogContractError, KeyError) as error:
            raise ValueError(str(error)) from None
        if sku in normalized and kind == "COUNT_ADJUSTMENT":
            raise ValueError("COUNT_ADJUSTMENT cannot contain duplicate SKUs")
        normalized[sku] = normalized.get(sku, Decimal(0)) + quantity
    if len(normalized) > MAX_MUTATION_LINES:
        raise ValueError(f"normalized lines exceed {MAX_MUTATION_LINES}")
    return kind, tuple({"sku": sku, "quantity": normalized[sku]} for sku in sorted(normalized))


def proposal(kind: object, lines: object) -> dict:
    kind, lines = normalize_mutation(kind, lines)
    return {"kind": kind, "lines": list(lines)}


def proposal_hash(*, shop_id: str, actor_sub: str, command_id: str, proposal: dict, expires_at: str) -> str:
    canonical = {
        "shop_id": shop_id,
        "actor_sub": actor_sub,
        "command_id": command_id,
        "expires_at": expires_at,
        "proposal": {
            "kind": proposal["kind"],
            "lines": [{"sku": line["sku"], "quantity": format(line["quantity"], "f")}
                      for line in proposal["lines"]],
        },
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
