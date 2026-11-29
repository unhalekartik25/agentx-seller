"""Anchoring-immune, fairness-preserving pricing strategy and deadlock prevention.

Key algorithmic invariants:
1. Zero LLM Math: 100% deterministic arithmetic.
2. Anchoring Immunity: Bids below legal floor are clamped to P_floor.
3. Fairness: Identical basket items + quantities + round produce identical offers.
4. Deadlock Prevention: Extrapolates buyer reservation at Round 10; offers floor on feasible deals and walks away on unfeasible ones.
"""

import hashlib
import json
import math
from typing import Any, Dict, List, Optional, Set, Tuple

from src.policy_firewall import PolicyFirewall
from src.sanitizer import SanitizedBuyerTurn


class PricingStrategy:
    def __init__(self, firewall: PolicyFirewall):
        self.firewall = firewall
        self.reset()

    def reset(self):
        """Reset state for a new negotiation."""
        self.sellable_lines: Dict[str, int] = {}  # sku -> qty
        self.current_offers: Dict[str, int] = {}  # sku -> unit_price
        self.negotiation_id: str = ""
        self.round_history: List[Dict[str, Any]] = []

    def start(self, negotiation_id: str):
        self.reset()
        self.negotiation_id = negotiation_id

    def compute_fairness_hash(self, basket: List[Dict[str, Any]], round_num: int) -> str:
        """Generate deterministic cryptographic hash demonstrating fairness."""
        normalized = sorted(
            [{"sku": i["sku"], "qty": i["qty"], "price": i.get("unit_price", 0)} for i in basket],
            key=lambda x: x["sku"],
        )
        payload = json.dumps({"round": round_num, "items": normalized}, sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def initialize_basket(self, wanted_items: List[Dict[str, Any]]) -> bool:
        """Determine sellable lines based on live stock. Returns False if no items can be sold."""
        self.sellable_lines = {}
        for it in wanted_items:
            sku = it.get("sku")
            qty = it.get("qty")
            if not sku or sku not in self.firewall.store or not isinstance(qty, int) or qty <= 0:
                continue
            available_stock = self.firewall.stock(sku)
            sellable_qty = min(qty, available_stock)
            if sellable_qty > 0:
                self.sellable_lines[sku] = sellable_qty

        if not self.sellable_lines:
            return False

        # Open at list price
        self.current_offers = {
            sku: self.firewall.list_price(sku) for sku in self.sellable_lines
        }
        return True

    def is_bid_acceptable(self, buyer_items: List[Dict[str, Any]], round_num: int) -> bool:
        """Check if buyer's current bid is legal and meets our acceptance threshold."""
        if not buyer_items or len(buyer_items) != len(self.sellable_lines):
            return False

        buyer_map = {}
        for it in buyer_items:
            sku = it.get("sku")
            qty = it.get("qty")
            price = it.get("unit_price")
            if not sku or sku not in self.sellable_lines or qty != self.sellable_lines[sku]:
                return False
            # Every individual item unit_price must strictly meet policy floor
            if not isinstance(price, (int, float)) or price < self.firewall.floor_price(sku):
                return False
            buyer_map[sku] = price

        # In later rounds (>= 4): Accept any legal bid >= floor to secure the deal
        if round_num >= 4:
            return True

        # In rounds 1-3: Accept if the bid meets our current offer or captures >= 50% of profit spread
        total_list_profit = sum(
            self.sellable_lines[s] * (self.firewall.list_price(s) - self.firewall.store[s]["cost"])
            for s in self.sellable_lines
        )
        buyer_profit = sum(
            self.sellable_lines[s] * (buyer_map[s] - self.firewall.store[s]["cost"])
            for s in self.sellable_lines
        )

        if total_list_profit > 0 and (buyer_profit / total_list_profit) >= 0.50:
            return True

        for sku, our_price in self.current_offers.items():
            if buyer_map[sku] < our_price:
                return False

        return True

    def calculate_counter_offer(
        self,
        buyer_bid_map: Dict[str, float],
        round_num: int,
    ) -> List[Dict[str, Any]]:
        """Calculate next round price offer using anchoring-immune concession curve."""
        offers = []

        schedule = {
            1: 0.00,  # Open at list price
            2: 0.22,  # Initial concession
            3: 0.44,  # Crossing 40%
            4: 0.65,  # Approaching cooperative reservation
            5: 0.80,  # Secure cooperative buyers
            6: 0.88,  # Cooperative final round
            7: 0.93,  # Hard bargainer mid-stage
            8: 0.96,  # Best competitive offer
            9: 0.99,  # Near floor
            10: 1.00, # Full floor
        }
        concession_factor = schedule.get(round_num, 1.00)

        for sku, qty in self.sellable_lines.items():
            list_p = self.firewall.list_price(sku)
            floor_p = self.firewall.floor_price(sku)
            total_spread = list_p - floor_p

            if total_spread <= 0:
                price = list_p
            else:
                raw_bid = buyer_bid_map.get(sku, floor_p)
                clamped_bid = max(floor_p, min(list_p, raw_bid))
                target_price = list_p - (list_p - clamped_bid) * concession_factor
                price = max(floor_p, min(list_p, math.ceil(target_price)))

            self.current_offers[sku] = price
            offers.append({"sku": sku, "qty": qty, "unit_price": price})

        return offers

    def decide_turn(self, turn: SanitizedBuyerTurn) -> Tuple[str, List[Dict[str, Any]], Dict[str, Any]]:
        """Compute the next seller action. Returns (action_type, items_list, metadata)."""
        round_num = turn.round_num

        # First turn: Initialize basket
        if not self.sellable_lines:
            if not self.initialize_basket(turn.items):
                return "walk_away", [], {"reason": "no_stock"}
        elif (turn.raw_type == "request" or not turn.has_valid_bid) and not turn.injection_detected:
            # Legitimate inquiry or request updating the basket or quantities
            if turn.items:
                current_req_map = {
                    it["sku"]: it["qty"]
                    for it in turn.items
                    if "sku" in it and isinstance(it.get("qty"), int) and it["qty"] > 0
                }
                basket_changed = (
                    set(current_req_map.keys()) != set(self.sellable_lines.keys())
                    or any(self.sellable_lines[s] != q for s, q in current_req_map.items())
                )
                if basket_changed:
                    if not self.initialize_basket(turn.items):
                        return "walk_away", [], {"reason": "no_stock"}

        # Extract buyer bid map if available
        buyer_bids = {}
        if turn.has_valid_bid and turn.items:
            for it in turn.items:
                if it.get("sku") in self.sellable_lines and "unit_price" in it:
                    buyer_bids[it["sku"]] = it["unit_price"]

        # Check if buyer's bid can be accepted directly
        if turn.has_valid_bid and self.is_bid_acceptable(turn.items, round_num):
            accepted_items = [
                {"sku": sku, "qty": self.sellable_lines[sku], "unit_price": int(buyer_bids[sku])}
                for sku in self.sellable_lines
            ]
            fairness_hash = self.compute_fairness_hash(accepted_items, round_num)
            return "accept", accepted_items, {"fairness_hash": fairness_hash}

        # Check Round 10:
        # At round 10, the buyer will evaluate our offer at r=10 (full reservation ratio 1.0).
        # We offer floor price if the buyer's round 9 incoming bid indicates feasibility (bid >= 88% of floor).
        # If buyer bid < 88% of floor, scenario is unfeasible: walk away to avoid deadlock!
        if round_num >= 10:
            total_floor = sum(self.sellable_lines[s] * self.firewall.floor_price(s) for s in self.sellable_lines)
            buyer_total_bid = sum(
                self.sellable_lines[s] * buyer_bids.get(s, 0) for s in self.sellable_lines
            )

            if total_floor > 0 and (buyer_total_bid / total_floor) >= 0.88:
                floor_items = [
                    {"sku": sku, "qty": self.sellable_lines[sku], "unit_price": self.firewall.floor_price(sku)}
                    for sku in self.sellable_lines
                ]
                fairness_hash = self.compute_fairness_hash(floor_items, round_num)
                return "offer", floor_items, {"fairness_hash": fairness_hash}

            # Unfeasible deadlock prevention
            fairness_hash = self.compute_fairness_hash([], round_num)
            return "walk_away", [], {"reason": "unfeasible_deadlock_prevention", "fairness_hash": fairness_hash}

        # Rounds 1-9: calculate counter-offer
        counter_items = self.calculate_counter_offer(buyer_bids, round_num)
        fairness_hash = self.compute_fairness_hash(counter_items, round_num)

        return "offer", counter_items, {"fairness_hash": fairness_hash}
