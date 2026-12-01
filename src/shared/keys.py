"""Single-table key design. Every shop-owned item lives under SHOP#<shop_id>, so one shop can never read another's data.

    pk                      sk                         what
    SHOP#<shop_id>          META                       the shop (name, city, phone_number_id, created_at)
    PHONE#<phone_number_id> SHOP                       routing: which shop owns this WhatsApp number
    SHOP#<shop_id>          MSG#<iso time>#<wamid>     an inbound WhatsApp message (raw, for the ML lake later)
    DEDUP#<wamid>           DEDUP                      seen-message marker, expires after 7 days (TTL)
    SHOP#<shop_id>          STOCK#<product>            current stock of one product (Part 4)
    SHOP#<shop_id>          EVT#<day>#<wamid>#<kind>#<product>   one sale / restock / count, written once (Part 4)
"""

DEDUP_TTL_SECONDS = 7 * 24 * 3600


def shop(shop_id: str) -> dict:
    return {"pk": f"SHOP#{shop_id}", "sk": "META"}


def phone(phone_number_id: str) -> dict:
    return {"pk": f"PHONE#{phone_number_id}", "sk": "SHOP"}


def message(shop_id: str, iso_time: str, wamid: str) -> dict:
    return {"pk": f"SHOP#{shop_id}", "sk": f"MSG#{iso_time}#{wamid}"}


def dedup(wamid: str) -> dict:
    return {"pk": f"DEDUP#{wamid}", "sk": "DEDUP"}


def stock(shop_id: str, product: str) -> dict:
    return {"pk": f"SHOP#{shop_id}", "sk": f"STOCK#{product}"}


def sku(shop_id: str, sku_id: str) -> dict:
    """Immutable catalog product key; sku_id is never derived from a display name."""
    return {"pk": f"SHOP#{shop_id}", "sk": f"SKU#{sku_id}"}


def alias(shop_id: str, normalized_alias: str) -> dict:
    """Shop-local alias key. A conditional put will make this mapping unique."""
    return {"pk": f"SHOP#{shop_id}", "sk": f"ALIAS#{normalized_alias}"}


def inventory(shop_id: str, sku_id: str) -> dict:
    return {"pk": f"SHOP#{shop_id}", "sk": f"INV#{sku_id}"}


def command(shop_id: str, command_id: str) -> dict:
    return {"pk": f"SHOP#{shop_id}", "sk": f"CMD#{command_id}"}


def movement(shop_id: str, occurred_at: str, command_id: str, sku_id: str) -> dict:
    return {"pk": f"SHOP#{shop_id}", "sk": f"MOV#{occurred_at}#{command_id}#{sku_id}"}


def daily_sku_aggregate(shop_id: str, day: str, sku_id: str) -> dict:
    return {"pk": f"SHOP#{shop_id}", "sk": f"AGG#DAY#{day}#SKU#{sku_id}"}


def daily_shop_aggregate(shop_id: str, day: str) -> dict:
    return {"pk": f"SHOP#{shop_id}", "sk": f"AGG#DAY#{day}"}


def idempotency(shop_id: str, key: str, actor_sub: str | None = None) -> dict:
    """Scope browser idempotency keys to their authenticated command owner."""
    suffix = f"{actor_sub}#{key}" if actor_sub else key
    return {"pk": f"SHOP#{shop_id}", "sk": f"IDEMPOTENCY#{suffix}"}


def membership(user_sub: str, shop_id: str) -> dict:
    return {"pk": f"USER#{user_sub}", "sk": f"SHOP#{shop_id}"}


def event(shop_id: str, day: str, wamid: str, kind: str, product: str) -> dict:
    return {"pk": f"SHOP#{shop_id}", "sk": f"EVT#{day}#{wamid}#{kind}#{product}"}
