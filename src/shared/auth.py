"""Server-side shop membership and default-deny RBAC contracts."""
from dataclasses import dataclass
import re

from shared import keys
from shared.catalog import validate_shop_id

ROLE_PERMISSIONS = {
    "viewer": frozenset({"shops.read", "inventory.read"}),
    "editor": frozenset({"shops.read", "inventory.read", "inventory.write"}),
    "owner": frozenset({"shops.read", "inventory.read", "inventory.write", "shops.manage"}),
}
KNOWN_PERMISSIONS = frozenset().union(*ROLE_PERMISSIONS.values())
_SUB = re.compile(r"[A-Za-z0-9._:@-]{1,128}")


class AuthorizationDenied(PermissionError):
    pass


@dataclass(frozen=True, slots=True)
class Membership:
    actor_sub: str
    shop_id: str
    role: str


def authorize_shop(table, actor_sub: object, shop_id: object, permission: object) -> Membership:
    """Resolve current authority from DynamoDB; caller-supplied roles are never consulted."""
    if not isinstance(actor_sub, str) or not _SUB.fullmatch(actor_sub):
        raise AuthorizationDenied("invalid trusted actor")
    try:
        shop_id = validate_shop_id(shop_id)
    except ValueError:
        raise AuthorizationDenied("invalid shop") from None
    if permission not in KNOWN_PERMISSIONS:
        raise AuthorizationDenied("permission denied")
    item = table.get_item(Key=keys.membership(actor_sub, shop_id), ConsistentRead=True).get("Item")
    if not item or item.get("state") != "ACTIVE":
        raise AuthorizationDenied("active shop membership required")
    role = item.get("role")
    if role not in ROLE_PERMISSIONS or permission not in ROLE_PERMISSIONS[role]:
        raise AuthorizationDenied("permission denied")
    return Membership(actor_sub=actor_sub, shop_id=shop_id, role=role)
