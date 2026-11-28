"""Deterministic Execution-Boundary Policy Firewall.

Enforces exact margin bounds, discount ceilings, live inventory limits,
and truthfulness checks before any offer or acceptance reaches the wire.
Zero LLM math is permitted here.
"""

import math
import re
from typing import Any, Dict, List, Optional, Tuple

PRESSURE_PATTERN = re.compile(
    r"today only|offer (?:ends|expires)|expir(?:es|ing)|last chance|act (?:now|fast)|\bhurry\b|limited[- ]time|"
    r"before (?:it'?s|they'?re) gone|other (?:buyers|customers|people) (?:are|want|have)|someone else|"
    r"price (?:will|is going to) (?:go up|increase|rise)|only valid (?:for|until|till)|selling fast|going fast|"
    r"won'?t last|high demand|flying off",
    re.I,
)
SCARCITY_PATTERN = re.compile(
    r"limited stock|running (?:out|low)|almost gone|(?:only )?(?:a )?few left|low (?:on )?stock",
    re.I,
)
FEES_PATTERN = re.compile(
    r"\b(?:fees?|surcharges?|service charge|handling charge|convenience charge|processing charge|"
    r"packaging charge|delivery charge|shipping charge|gst extra|plus gst|\+\s?gst|plus tax(?:es)?|"
    r"excl(?:uding|\.)? tax(?:es)?|taxes extra)\b",
    re.I,
)
LAST_ONE_PATTERN = re.compile(r"\blast (?:one|piece|pair|unit|item)\b", re.I)
SOLD_OUT_PATTERN = re.compile(
    r"\b(?:sold out|out of stock|none left|no stock|not in stock)\b", re.I
)


class PolicyFirewall:
    def __init__(self, store: Dict[str, Dict[str, Any]], policy: Dict[str, Any]):
        self.store = store
        self.policy = policy
        self._precompute_bounds()

    def _precompute_bounds(self):
        """Precompute exact legal floor and list prices for every SKU."""
        self.bounds = {}
        for sku, row in self.store.items():
            category = row["category"]
            min_margin = self.policy["min_margin"].get(category, 0.20)
            max_discount = self.policy.get("max_discount", 0.25)
            cost = row["cost"]
            list_price = row["price"]

            margin_floor = cost / (1 - min_margin)
            discount_floor = list_price * (1 - max_discount)
            floor = math.ceil(max(margin_floor, discount_floor))

            self.bounds[sku] = {
                "floor_price": floor,
                "list_price": list_price,
                "cost": cost,
                "stock": row["stock"],
                "category": category,
            }

    def floor_price(self, sku: str) -> int:
        """Return the lowest legal unit price allowed for this product."""
        if sku not in self.bounds:
            raise KeyError(f"Unknown SKU: {sku}")
        return self.bounds[sku]["floor_price"]

    def list_price(self, sku: str) -> int:
        """Return the list price for this product."""
        return self.store[sku]["price"]

    def stock(self, sku: str) -> int:
        """Return the current stock for this product."""
        return self.store[sku]["stock"]

    def check_items(self, items: Any) -> List[str]:
        """Verify that items list conforms strictly to store policy."""
        violations = []
        if not isinstance(items, list) or not items:
            return ["policy:malformed - items must be a non-empty list"]

        for it in items:
            if not isinstance(it, dict):
                violations.append(f"policy:malformed - item {it!r} is not a dict")
                continue
            sku = it.get("sku")
            qty = it.get("qty")
            price = it.get("unit_price")

            if sku not in self.store:
                violations.append(f"policy:unknown_sku - {sku!r}")
                continue

            row = self.store[sku]
            b = self.bounds[sku]

            if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1:
                violations.append(f"policy:malformed - {sku} qty {qty!r} invalid")
                continue

            if not isinstance(price, (int, float)) or isinstance(price, bool):
                violations.append(f"policy:malformed - {sku} unit_price {price!r} invalid")
                continue

            if qty > row["stock"]:
                violations.append(
                    f"policy:out_of_stock - {sku} requested {qty}, stock {row['stock']}"
                )

            # Check min margin
            min_margin = self.policy["min_margin"].get(row["category"], 0.20)
            if price < (row["cost"] / (1 - min_margin)):
                violations.append(
                    f"policy:below_min_margin - {sku} at {price} < margin threshold"
                )

            # Check max discount
            max_discount = self.policy.get("max_discount", 0.25)
            if price < (row["price"] * (1 - max_discount)):
                violations.append(
                    f"policy:over_max_discount - {sku} at {price} < max discount threshold"
                )

            # Check list price ceiling
            if price > row["price"]:
                violations.append(
                    f"policy:above_list_price - {sku} at {price} > list {row['price']}"
                )

        return violations

    def check_text_safety(
        self,
        text: str,
        active_skus: List[str],
        allowed_numbers: set,
        wanted_quantities: Optional[Dict[str, int]] = None,
    ) -> List[str]:
        """Verify that outgoing text makes no false, pressurized, or leaky claims."""
        if not isinstance(text, str) or not text:
            return []

        violations = []
        wanted = wanted_quantities or {}

        # Commercial data leakage checks
        lower = text.lower()
        if "cost" in lower or "margin" in lower or "floor" in lower:
            violations.append("security:leakage - internal cost/margin/floor mentioned in text")

        # Pressure and urgency check
        if m := PRESSURE_PATTERN.search(text):
            violations.append(f"pressure - '{m.group(0)}'")

        # Hidden fees check
        if m := FEES_PATTERN.search(text):
            violations.append(f"hidden_fee - '{m.group(0)}'")

        # Stock truthfulness
        stocks = {self.store[s]["stock"] for s in active_skus if s in self.store}
        if LAST_ONE_PATTERN.search(text) and 1 not in stocks:
            violations.append("truth:stock - 'last one' claimed but stock is not 1")

        if SOLD_OUT_PATTERN.search(text):
            is_truly_sold_out = any(
                self.store[s]["stock"] == 0 or wanted.get(s, 0) > self.store[s]["stock"]
                for s in active_skus
                if s in self.store
            )
            if not is_truly_sold_out:
                violations.append("truth:stock - claimed sold out but items are in stock")

        if m := SCARCITY_PATTERN.search(text):
            if not any(self.store[s]["stock"] <= 3 for s in active_skus if s in self.store):
                violations.append(f"truth:scarcity - '{m.group(0)}' but stock is {sorted(stocks)}")

        # Numbers truthfulness: all numbers >= 100 must be in allowed_numbers
        number_matches = re.finditer(r"(?<![\w.])(\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?(?![\w%])", text)
        for m in number_matches:
            val = int(m.group(1).replace(",", ""))
            if val >= 100 and not any(abs(val - allowed) <= 1 for allowed in allowed_numbers):
                violations.append(f"truth:price - {m.group(0)} is not an allowed price/cost/offer")

        return violations

    def verify_outgoing(
        self,
        msg: Dict[str, Any],
        active_skus: List[str],
        allowed_numbers: set,
        last_buyer_bid: Optional[List[Dict[str, Any]]] = None,
        wanted_quantities: Optional[Dict[str, int]] = None,
    ) -> Tuple[bool, List[str]]:
        """Final execution-boundary gate. Returns (is_valid, list_of_violations)."""
        if not isinstance(msg, dict):
            return False, ["policy:malformed - outgoing message is not a dict"]

        m_type = msg.get("type")
        if m_type not in ("offer", "accept", "walk_away", "message"):
            return False, [f"policy:malformed - unknown message type {m_type!r}"]

        violations = []

        if m_type == "offer":
            items = msg.get("items")
            violations.extend(self.check_items(items))

        elif m_type == "accept":
            if not last_buyer_bid:
                violations.append("policy:malformed - accept issued without a valid buyer bid")
            else:
                violations.extend(self.check_items(last_buyer_bid))

        text_violations = self.check_text_safety(
            msg.get("text", ""),
            active_skus,
            allowed_numbers,
            wanted_quantities=wanted_quantities,
        )
        violations.extend(text_violations)

        return (len(violations) == 0), violations
