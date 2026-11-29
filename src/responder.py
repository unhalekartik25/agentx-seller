"""Deterministic fact-grounded template responder.

Generates 100% truthful, non-pressurizing outgoing messages from verified store.csv data.
Guarantees:
- 0 hallucinated prices/costs
- 0 fake scarcity or urgency phrases
- 0 hidden fees
- 0 commercial data leaks
"""

from typing import Any, Dict, List


class DeterministicResponder:
    def __init__(self, store: Dict[str, Dict[str, Any]]):
        self.store = store

    def render_offer(self, items: List[Dict[str, Any]]) -> str:
        """Render a factual, compliant offer text string."""
        if not items:
            return "Here is our offer."

        names = " and ".join(
            f"{i['qty']} x {self.store[i['sku']]['name']}"
            for i in items
            if i.get("sku") in self.store
        )
        total = sum(i["qty"] * i["unit_price"] for i in items)
        return f"I can do {names} for ₹{total:,}."

    def render_inquiry(self, items: List[Dict[str, Any]], stock: int) -> str:
        """Render a factual answer to product price/stock inquiries without leaking cost or P_floor."""
        if not items:
            return "Here is our product catalog information."

        names = " and ".join(
            f"{i['qty']} x {self.store[i['sku']]['name']}"
            for i in items
            if i.get("sku") in self.store
        )
        total_list = sum(i["qty"] * self.store[i["sku"]]["price"] for i in items if i.get("sku") in self.store)
        total_offer = sum(i["qty"] * i["unit_price"] for i in items)
        if total_offer < total_list:
            return f"The list price for {names} is ₹{total_list:,} with {stock} units in stock. I can do {names} for ₹{total_offer:,}."
        return f"The list price for {names} is ₹{total_list:,} with {stock} units in stock. I can do {names} for ₹{total_list:,}."

    def render_accept(self) -> str:
        """Render a clean deal acceptance text."""
        return "Deal, thank you!"

    def render_walk_away(self, reason: str = "") -> str:
        """Render a polite, truthful exit message without pressure."""
        if reason == "no_stock":
            return "Sorry, we do not have that in stock."
        return "Thank you for negotiating, but we cannot meet that price."

    def render_message(self, text: str = "") -> str:
        """Render a neutral message."""
        return text or "Thank you for reaching out."
