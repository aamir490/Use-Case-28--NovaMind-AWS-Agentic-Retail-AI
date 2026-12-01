"""Shop membership and default-deny RBAC contracts."""
from uuid import uuid4

import pytest

from shared import keys
from shared.auth import AuthorizationDenied, authorize_shop


def membership(table, user, shop, role, state="ACTIVE"):
    table.put_item(Item={**keys.membership(user, shop), "role": role, "state": state})


@pytest.mark.parametrize(("role", "permission"), (("owner", "shops.manage"),
                                                    ("editor", "inventory.write"),
                                                    ("viewer", "inventory.read")))
def test_role_permission_matrix_allows_only_declared_capabilities(aws, role, permission):
    membership(aws["table"], "user-01", "casa-01", role)
    assert authorize_shop(aws["table"], "user-01", "casa-01", permission).role == role


def test_cross_shop_access_is_denied(aws):
    membership(aws["table"], "user-01", "casa-01", "owner")
    with pytest.raises(AuthorizationDenied):
        authorize_shop(aws["table"], "user-01", "rabat-02", "shops.read")


def test_inactive_membership_is_denied(aws):
    membership(aws["table"], "user-01", "casa-01", "editor", state="INACTIVE")
    with pytest.raises(AuthorizationDenied):
        authorize_shop(aws["table"], "user-01", "casa-01", "inventory.read")


def test_invalid_role_and_unknown_permission_default_to_deny(aws):
    membership(aws["table"], "user-01", "casa-01", "administrator")
    with pytest.raises(AuthorizationDenied):
        authorize_shop(aws["table"], "user-01", "casa-01", "inventory.read")
    membership(aws["table"], "user-02", "casa-01", "owner")
    with pytest.raises(AuthorizationDenied):
        authorize_shop(aws["table"], "user-02", "casa-01", "inventory.delete")


def test_viewer_can_read_but_cannot_submit_inventory_write(aws):
    from commands import handler as commands

    membership(aws["table"], "viewer-01", "casa-01", "viewer")
    assert authorize_shop(aws["table"], "viewer-01", "casa-01", "inventory.read").role == "viewer"
    commands._table = aws["table"]
    with pytest.raises(AuthorizationDenied):
        commands.create_command(shop_id="casa-01", actor_sub="viewer-01", role="owner",
                                idempotency_key=str(uuid4()), request={"kind": "SALE", "quantity": 1})


def test_supplied_role_is_ignored_and_current_membership_role_is_persisted(aws):
    from commands import handler as commands

    membership(aws["table"], "editor-01", "casa-01", "editor")
    commands._table = aws["table"]
    command = commands.create_command(shop_id="casa-01", actor_sub="editor-01", role="owner",
                                      idempotency_key=str(uuid4()), request={"kind": "RESTOCK", "quantity": 1})
    assert command["role"] == "editor"
