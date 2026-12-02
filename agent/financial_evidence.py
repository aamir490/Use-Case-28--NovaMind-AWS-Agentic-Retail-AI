
"""Deterministic presentation of trusted retail analytics evidence."""
import json
from datetime import date
from decimal import Decimal


def number(value):
    if isinstance(value, bool):
        raise ValueError("invalid quantity")
    n = Decimal(str(value))
    if not n.is_finite() or n < 0:
        raise ValueError("invalid quantity")
    return n


def money(value):
    n = number(value)
    if n != n.to_integral_value():
        raise ValueError("invalid paise")
    whole, fraction = divmod(int(n), 100)
    digits = str(whole)
    if len(digits) > 3:
        tail, head = digits[-3:], digits[:-3]
        groups = []
        while head:
            groups.insert(0, head[-2:])
            head = head[:-2]
        digits = ",".join(groups + [tail])
    return f"\u20b9{digits}.{fraction:02d}"


def label(value):
    text = str(value or "").replace("\n", " ").replace("\r", " ")
    for ch in ("|", "<", ">", "`", "*", "[", "]", "\\"):
        text = text.replace(ch, " ")
    return text[:120]


def tool_data(result):
    if result.get("status") != "success" or result.get("isError"):
        raise ValueError("tool unsuccessful")

    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        data = structured
    else:
        candidates = []
        for block in result.get("content", []):
            value = block.get("json")
            if value is None and isinstance(block.get("text"), str):
                try:
                    value = json.loads(block["text"])
                except ValueError:
                    continue
            if isinstance(value, dict):
                candidates.append(value)

        if not candidates or any(x != candidates[0] for x in candidates):
            raise ValueError("ambiguous tool evidence")
        data = candidates[0]

    if "error" in data:
        raise ValueError("tool rejected request")

    return data


def sales_report(data, inputs):
    start = date.fromisoformat(data["from_date"])
    end = date.fromisoformat(data["to_date"])

    if not 0 <= (end-start).days <= 30:
        raise ValueError("invalid reporting window")

    if (data["from_date"] != inputs.get("from_date")
        or data["to_date"] != inputs.get("to_date")
        or data.get("sku") != inputs.get("sku")
        or data["currency"] != "INR"):
        raise ValueError("evidence scope mismatch")

    total = number(data["total_sales_paise"])
    quantity = number(data["total_sold_quantity"])
    days = data["days"]

    if len(days) != data["recorded_days"]:
        raise ValueError("recorded days mismatch")

    seen = set()
    sales_sum = Decimal(0)
    quantity_sum = Decimal(0)

    lines = [
        f"## Recorded sales: {start} to {end}",
        f"- **Total revenue:** {money(total)}",
        f"- **Quantity sold:** {quantity:f}",
        f"- **Recorded days:** {len(days)} of {(end-start).days+1}",
    ]

    if data.get("sku"):
        lines.append(f"- **SKU:** {label(data['sku'])}")

    if days:
        lines += ["", "| Date | Revenue | Quantity |",
                  "|---|---:|---:|"]

    for row in days:
        day = date.fromisoformat(row["date"])
        amount = number(row["sales_paise"])
        qty = number(row["sold_quantity"])

        if day in seen or not start <= day <= end:
            raise ValueError("invalid daily evidence")

        seen.add(day)
        sales_sum += amount
        quantity_sum += qty

        lines.append(f"| {day} | {money(amount)} | {qty:f} |")

    if sales_sum != total or quantity_sum != quantity:
        raise ValueError("sales evidence does not reconcile")

    lines += [
        "",
        "Totals include recorded aggregates only. "
        "Missing dates do not establish zero sales."
    ]

    return "\n".join(lines)


def reorder_report(data):
    items = data["items"]
    if len(items) > 100:
        raise ValueError("unexpected result size")

    lines = [
        "## Replenishment insights",
        "",
        "| Product / SKU | Stock | Reorder level | Suggested units |",
        "|---|---:|---:|---:|",
    ]

    for row in items:
        sku = label(row["sku"])
        name = label(row.get("name") or row.get("product_name") or sku)
        stock = number(row["quantity"])
        threshold = number(row["reorder_level"])
        suggested = number(row["suggested_reorder_units"])
        lines.append(
            f"| {name} ({sku}) | {stock:f} | "
            f"{threshold:f} | {suggested:f} |"
        )

    if not items:
        lines += ["", "No replenishment suggestions returned."]

    if data.get("truncated"):
        lines += ["", "Only the returned subset is shown."]

    if data.get("products_missing_stock_or_threshold"):
        lines += ["", "Some products have incomplete stock evidence."]

    lines += [
        "",
        "Suggestions use recorded demand and current stock. "
        "They are not forecasts or purchase orders."
    ]

    return "\n".join(lines)


class FinancialEvidence:
    tracked = {"get_sales_summary", "get_reorder_insights"}

    def __init__(self):
        self.expected = 0
        self.completed = 0
        self.reports = []
        self.invalid = False

    def begin(self, event):
        name = event.tool_use.get("name", "").split("___")[-1]
        if name in self.tracked:
            self.expected += 1

    def capture(self, event):
        name = event.tool_use.get("name", "").split("___")[-1]
        if name not in self.tracked:
            return

        self.completed += 1

        try:
            data = tool_data(event.result)
            if name == "get_sales_summary":
                report = sales_report(data, event.tool_use["input"])
            else:
                report = reorder_report(data)

            if report not in self.reports:
                self.reports.append(report)
        except Exception:
            self.invalid = True

    def finalize(self, original):
        if not self.expected and not self.completed:
            return original

        if ("error" in original or self.invalid
            or self.expected != self.completed
            or not self.reports):
            return {"error": "AI_RESPONSE_INCOMPLETE"}

        reply = "\n\n".join(self.reports)

        if len(reply) > 4000:
            return {"error": "AI_RESPONSE_INCOMPLETE"}

        return {"reply": reply}
