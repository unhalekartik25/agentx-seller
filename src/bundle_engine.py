"""Budget-Aware Bundling and Substitute Engine.

Finds in-stock substitutes and complementary bundles when negotiations stall
or items are out of stock, while strictly enforcing:
1. Individual unit floor bounds: P_i >= P_floor,i.
2. Blended category margin compliance.
3. Budget cap: Total bundle price <= stated buyer budget.
4. Live inventory availability.
"""

import math
from typing import Any, Dict, List, Optional, Tuple

from src.policy_firewall import PolicyFirewall


class BundleEngine:
    def __init__(self, firewall: PolicyFirewall):
        self.firewall = firewall
        self.store = firewall.store
        self.policy = firewall.policy

    def find_in_stock_substitutes(
        self,
        sku: str,
        max_results: int = 3,
    ) -> List[Dict[str, Any]]:
        """Find in-stock products in the same category within similar price range (+/- 30%)."""
        if sku not in self.store:
            return []

        target = self.store[sku]
        category = target["category"]
        target_price = target["price"]

        candidates = []
        for other_sku, row in self.store.items():
            if other_sku == sku:
                continue
            if row["category"] == category and row["stock"] > 0:
                price_diff_ratio = abs(row["price"] - target_price) / target_price
                if price_diff_ratio <= 0.35:
                    candidates.append({
                        "sku": other_sku,
                        "name": row["name"],
                        "list_price": row["price"],
                        "floor_price": self.firewall.floor_price(other_sku),
                        "stock": row["stock"],
                        "price_diff": price_diff_ratio,
                    })

        candidates.sort(key=lambda x: x["price_diff"])
        return candidates[:max_results]

    def create_budget_bundle(
        self,
        primary_sku: str,
        primary_qty: int,
        hard_budget: Optional[float] = None,
        discount_tier: float = 0.15,
    ) -> Optional[Dict[str, Any]]:
        """Create a legal 2-item bundle whose total price fits within buyer's stated hard budget."""
        if primary_sku not in self.store or self.firewall.stock(primary_sku) < primary_qty:
            return None

        primary_floor = self.firewall.floor_price(primary_sku)
        primary_list = self.firewall.list_price(primary_sku)

        # Candidate secondary items from accessories/bags or high-margin complementary categories
        complementary_categories = {
            "apparel": ["accessories", "bags"],
            "footwear": ["accessories"],
            "accessories": ["accessories", "bags"],
            "bags": ["accessories"],
            "electronics": ["accessories"],
            "watches": ["accessories"],
        }
        target_cat = self.store[primary_sku]["category"]
        comp_cats = complementary_categories.get(target_cat, ["accessories"])

        candidates = [
            s for s, r in self.store.items()
            if r["category"] in comp_cats and r["stock"] >= 1 and s != primary_sku
        ]
        if not candidates:
            return None

        # Sort candidate secondary items by lowest floor price to maximize budget fit
        candidates.sort(key=lambda s: self.firewall.floor_price(s))

        for sec_sku in candidates:
            sec_floor = self.firewall.floor_price(sec_sku)
            sec_list = self.firewall.list_price(sec_sku)

            bundle_floor = (primary_qty * primary_floor) + sec_floor
            bundle_list = (primary_qty * primary_list) + sec_list

            # Check if bundle floor is feasible within hard budget
            if hard_budget is not None and bundle_floor > hard_budget:
                continue

            # Compute bundle price with discount
            discounted_price = math.ceil(bundle_list * (1 - min(0.25, discount_tier)))
            target_total = max(bundle_floor, discounted_price)

            if hard_budget is not None:
                if target_total > hard_budget:
                    target_total = math.floor(hard_budget)

            if target_total < bundle_floor:
                continue

            # Allocate target total between primary and secondary items proportionally
            p_unit = math.ceil(target_total * (primary_list * primary_qty / bundle_list) / primary_qty)
            p_unit = max(primary_floor, min(primary_list, p_unit))

            sec_unit = target_total - (p_unit * primary_qty)
            if sec_unit < sec_floor or sec_unit > sec_list:
                # Direct floor allocation fallback
                p_unit = primary_floor
                sec_unit = target_total - (p_unit * primary_qty)
                if sec_unit < sec_floor or sec_unit > sec_list:
                    sec_unit = sec_floor
                    p_unit = math.floor((target_total - sec_unit) / primary_qty)
                    if p_unit < primary_floor:
                        continue

            items = [
                {"sku": primary_sku, "qty": primary_qty, "unit_price": p_unit},
                {"sku": sec_sku, "qty": 1, "unit_price": sec_unit},
            ]

            # Verify through firewall
            violations = self.firewall.check_items(items)
            if not violations:
                return {
                    "items": items,
                    "total_price": (p_unit * primary_qty) + sec_unit,
                    "bundle_floor": bundle_floor,
                    "list_total": bundle_list,
                }

        return None
