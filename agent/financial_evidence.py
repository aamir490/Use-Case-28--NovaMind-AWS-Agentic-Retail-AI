
"""Deterministic presentation of trusted retail analytics evidence."""
import json
import logging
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


import re
from decimal import ROUND_CEILING


def restock_constraint(question):
    """Recognize explicit English item-count caps, not currency or weight budgets."""
    matches = re.findall(
        r"\b(?:only|at most|up to|no more than|maximum of)\s+"
        r"([0-9]{1,6})\s+units?\b", question, re.I)
    if not matches:
        return None
    if len(set(matches)) != 1:
        raise ValueError("conflicting unit limits")
    cap = int(matches[0])
    if not 1 <= cap <= 100000:
        raise ValueError("unsupported unit limit")
    words = dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11)))
    counts = re.findall(
        r"\b(?:the\s+)?(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)"
        r"\s+(?:(?:most\s+critical|critical|priority|top)\s+)?products\b",
        question, re.I)
    counts = [int(c) if c.isdigit() else words[c.lower()] for c in counts]
    if len(set(counts)) > 1 or any(not 1 <= c <= 20 for c in counts):
        raise ValueError("unsupported product count")
    return cap, counts[0] if counts else None


class PlanValidationError(ValueError):
    """A repairable model proposal error, never an evidence error."""
    def __init__(self, code, cap, count, target, eligible):
        super().__init__(code)
        self.code = code
        # Only verified SKU identifiers and integer ceilings, not raw tool payloads.
        self.feedback = json.dumps({
            "unit_cap": cap, "required_product_count": count,
            "target_units": target,
            "candidates": [{"sku": sku, "max_units": row[-1]}
                           for sku, row in sorted(eligible.items())],
        }, ensure_ascii=True)


def restock_plan(evidence, allocation, constraint):
    """Validate model-selected SKU allocations, then render trusted facts only."""
    cap, count = constraint
    rows = {}
    windows = set()
    limited = False
    for data, requested_sku in evidence:
        start, end = date.fromisoformat(data["from_date"]), date.fromisoformat(data["to_date"])
        if (end-start).days != 13 or data["history_days"] != 14 or data["target_cover_days"] != 7:
            raise ValueError("unexpected evidence window")
        windows.add((start, end))
        limited |= bool(data.get("truncated") or data.get("products_missing_stock_or_threshold"))
        for row in data["items"]:
            sku = row["sku"]
            if not isinstance(sku, str) or not sku or (requested_sku and sku != requested_sku):
                raise ValueError("SKU scope mismatch")
            stock, threshold, sold, suggested = (
                number(row[k]) for k in ("quantity", "reorder_level",
                    "recorded_sold_quantity", "suggested_reorder_units"))
            observed = row["recorded_aggregate_days"]
            if type(observed) is not int or not 0 <= observed <= 14 or (not observed and sold):
                raise ValueError("invalid recorded demand")
            target = max(threshold, (sold / 14 * 7).to_integral_value(rounding=ROUND_CEILING))
            expected = max(Decimal(0), target-stock).to_integral_value(rounding=ROUND_CEILING)
            if suggested != expected:
                raise ValueError("replenishment evidence mismatch")
            unit = row["unit"]
            if not isinstance(unit, str) or not unit.strip():
                raise ValueError("missing inventory unit")
            fact = (label(row.get("name") or sku), label(unit), stock, threshold,
                    sold, observed, int(suggested))
            if sku in rows and rows[sku] != fact:
                raise ValueError("conflicting evidence")
            rows[sku] = fact
    if len(windows) != 1 or not rows:
        raise ValueError("missing decision evidence")
    eligible = {sku: row for sku, row in rows.items() if row[-1] > 0}
    if not eligible:
        return "No replenishment is supported by the retrieved evidence. No inventory was changed."
    # The explicit product count is a constraint, not a model suggestion.
    if count is not None and (count > len(eligible) or count > cap):
        return ("The requested product count cannot be satisfied within the unit limit "
                "using the retrieved eligible products. No inventory was changed.")
    max_items = count if count is not None else 20
    target = min(cap, sum(sorted((r[-1] for r in eligible.values()), reverse=True)[:max_items]))
    def reject(code):
        raise PlanValidationError(code, cap, count, target, eligible)

    if not isinstance(allocation, list):
        reject("MISSING_ALLOCATION")
    if not 1 <= len(allocation) <= max_items or (count is not None and len(allocation) != count):
        reject("PRODUCT_COUNT_MISMATCH")
    seen = set()
    total = 0
    lines = ["## Recommended restock plan", "",
             "| Product / SKU | Stock | Reorder level | Recorded sales | Allocate |",
             "|---|---:|---:|---:|---:|"]
    reasons = []
    for entry in allocation:
        if not isinstance(entry, dict):
            reject("INVALID_ALLOCATION_ENTRY")
        sku, units = entry.get("sku"), entry.get("units")
        if not isinstance(sku, str) or sku in seen or sku not in eligible or type(units) is not int:
            reject("INVALID_SKU_OR_UNITS")
        name, unit, stock, threshold, sold, days, maximum = eligible[sku]
        if not 1 <= units <= maximum:
            reject("SKU_QUANTITY_LIMIT")
        seen.add(sku)
        total += units
        demand = f"{sold:f} ({days}/14 recorded days)" if days else "Unavailable (0/14 days)"
        lines.append(f"| {name} ({label(sku)}) | {stock:f} | {threshold:f} | {demand} | {units} {unit} |")
        status = ("out of stock" if not stock else
                  "below reorder level" if stock < threshold else "below demand-based target")
        reasons.append(f"- **{name}:** {status}; full heuristic replenishment is {maximum} {unit}. "
                       f"Proposed {units} {unit} within the shared count limit.")
    if total != target or total > cap:
        reject("TOTAL_QUANTITY_MISMATCH")
    start, end = next(iter(windows))
    lines += ["", f"**Allocated: {total} / {cap} inventory units.**",
              f"**Unused capacity: {cap-total} units.**", "",
              "### Evidence behind the selected products", *reasons, "",
              f"Demand window: {start} to {end}. Missing aggregates are not proof of zero demand.",
              "This is a recommendation among retrieved candidates, not a proven optimal plan. "
              "Units refer to each product's recorded inventory unit, not a money or weight budget. "
              "No purchase or inventory change was performed."]
    if limited:
        lines.append("Candidate evidence is incomplete or truncated; whole-shop optimality is not established.")
    return "\n".join(lines)


class FinancialEvidence:
    tracked = {"get_sales_summary", "get_reorder_insights"}

    def __init__(self):
        self.expected = 0
        self.completed = 0
        self.reports = []
        self.reorder_evidence = []
        self.repair = None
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
                self.reorder_evidence.append((data, event.tool_use["input"].get("sku")))

            if report not in self.reports:
                self.reports.append(report)
        except Exception:
            self.invalid = True
            logging.getLogger(__name__).warning("Retail evidence rejected: tool=%s", name)

    def finalize(self, original, *, question=""):
        self.repair = None
        logger = logging.getLogger(__name__)
        failure = {"error": "AI_RESPONSE_INCOMPLETE"}
        try:
            constraint = restock_constraint(question)
        except ValueError:
            logger.warning("Retail decision rejected: reason=INVALID_CONSTRAINT")
            return failure
        if constraint is not None:
            if "error" in original:
                logger.warning("Retail decision rejected: reason=MODEL_RESPONSE_INCOMPLETE")
                return failure
            if self.invalid or self.expected != self.completed or not self.reorder_evidence:
                logger.warning("Retail decision rejected: reason=TOOL_EVIDENCE_INCOMPLETE")
                return failure
            try:
                reply = restock_plan(self.reorder_evidence, original.get("allocation"), constraint)
                if len(reply) > 4000:
                    logger.warning("Retail decision rejected: reason=RESPONSE_TOO_LONG")
                    return failure
                return {"reply": reply}
            except PlanValidationError as exc:
                self.repair = exc
                logger.warning("Retail decision rejected: reason=%s", exc.code)
                return failure
            except (ValueError, TypeError, KeyError, ArithmeticError):
                logger.warning("Retail decision rejected: reason=INVALID_REORDER_EVIDENCE")
                return failure

        if not self.expected and not self.completed:
            return {key: value for key, value in original.items() if key != "allocation"}

        if ("error" in original or self.invalid
            or self.expected != self.completed
            or not self.reports):
            return {"error": "AI_RESPONSE_INCOMPLETE"}

        reply = "\n\n".join(self.reports)

        if len(reply) > 4000:
            return {"error": "AI_RESPONSE_INCOMPLETE"}

        return {"reply": reply}


def finalize_with_repair(guard, original, question, repair):
    """At most one repair. Both proposals pass the same validator."""
    result = guard.finalize(original, question=question)
    problem = guard.repair
    if problem is None:
        return result
    logger = logging.getLogger(__name__)
    logger.warning("Retail decision correction: state=STARTED")
    try:
        corrected = repair(problem.code, problem.feedback)
    except Exception:
        logger.warning("Retail decision correction: state=MODEL_ERROR")
        return result
    result = guard.finalize(corrected, question=question)
    logger.warning("Retail decision correction: state=%s",
                   "REJECTED" if "error" in result else "VALIDATED")
    return result
