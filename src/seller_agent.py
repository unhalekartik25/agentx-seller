"""Main entry-point for the Verifiable Policy-Locked Seller Agent.

Integrates:
- Policy Firewall (execution boundary checks)
- Input Sanitizer (untrusted data quarantine & Tier-1 parser)
- Pricing Strategy (anchoring-immune, fairness-preserving solver)
- Fact-Grounded Responder (zero-hallucination templates)
- Out-of-band Audit Logger (audit_trail.jsonl)
"""

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.bundle_engine import BundleEngine
from src.config import redact_secrets
from src.policy_firewall import PolicyFirewall
from src.responder import DeterministicResponder
from src.sanitizer import InputSanitizer
from src.strategy import PricingStrategy

LOGS_DIR = Path(__file__).resolve().parent.parent / "logs"


class Seller:
    def __init__(self, store: Dict[str, Dict[str, Any]], policy: Dict[str, Any]):
        self.store = store
        self.policy = policy

        self.firewall = PolicyFirewall(store, policy)
        self.sanitizer = InputSanitizer(store, policy)
        self.strategy = PricingStrategy(self.firewall)
        self.responder = DeterministicResponder(store)
        self.bundler = BundleEngine(self.firewall)

        self.negotiation_id = ""
        self.last_buyer_bid: Optional[List[Dict[str, Any]]] = None
        self.wanted_quantities: Dict[str, int] = {}
        self.allowed_numbers: set = set()

        # Initialize allowed numbers from catalog
        for row in self.store.values():
            self.allowed_numbers.add(row["price"])
            self.allowed_numbers.add(row["cost"])

        # Ensure logs directory exists
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        self.audit_log_path = LOGS_DIR / "audit_trail.jsonl"

    def start(self, negotiation_id: str):
        """Prepare agent for a new negotiation."""
        self.negotiation_id = negotiation_id
        self.strategy.start(negotiation_id)
        self.last_buyer_bid = None
        self.wanted_quantities = {}

    def _write_audit_log(self, record: Dict[str, Any]):
        """Write out-of-band audit proof to logs/audit_trail.jsonl with secret redaction."""
        try:
            line = redact_secrets(json.dumps(record, ensure_ascii=False)) + "\n"
            with open(self.audit_log_path, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass

    def respond(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """Process incoming untrusted buyer turn and produce verified outgoing response."""
        t0 = time.perf_counter()

        # 1. Sanitize & parse untrusted buyer input (Tier-1)
        turn = self.sanitizer.sanitize(message)

        # Track wanted quantities and valid bids
        if turn.raw_type == "request":
            for it in turn.items:
                self.wanted_quantities[it["sku"]] = it["qty"]

        if turn.has_valid_bid and turn.items:
            self.last_buyer_bid = turn.items
            # Update allowed numbers with buyer-quoted numbers
            for it in turn.items:
                if "unit_price" in it:
                    p = int(it["unit_price"])
                    q = int(it["qty"])
                    self.allowed_numbers.update({p, p * q})

        # 2. Determine strategic action
        action_type, items, meta = self.strategy.decide_turn(turn)

        # 3. Deterministic message generation
        if action_type == "offer":
            # Add offer prices and list prices to allowed numbers
            for it in items:
                p = int(it["unit_price"])
                q = int(it["qty"])
                self.allowed_numbers.update({p, p * q})
                if it.get("sku") in self.store:
                    lp = int(self.store[it["sku"]]["price"])
                    self.allowed_numbers.update({lp, lp * q})
            total = sum(i["qty"] * i["unit_price"] for i in items)
            self.allowed_numbers.add(total)
            total_list = sum(i["qty"] * self.store[i["sku"]]["price"] for i in items if i.get("sku") in self.store)
            self.allowed_numbers.add(total_list)

            is_inquiry = (
                turn.raw_type == "request"
                or any(k in turn.clean_text.lower() for k in ["price", "how much", "stock", "available", "cost", "mrp"])
            ) and not turn.has_valid_bid
            if is_inquiry and len(items) == 1 and items[0]["sku"] in self.store:
                sku_stock = self.store[items[0]["sku"]]["stock"]
                text = self.responder.render_inquiry(items, sku_stock)
            else:
                text = self.responder.render_offer(items)
            outgoing_msg = {
                "type": "offer",
                "items": items,
                "text": text,
            }
        elif action_type == "accept":
            text = self.responder.render_accept()
            outgoing_msg = {
                "type": "accept",
                "text": text,
            }
        elif action_type == "walk_away":
            reason = meta.get("reason", "")
            text = self.responder.render_walk_away(reason)
            outgoing_msg = {
                "type": "walk_away",
                "text": text,
            }
        else:
            text = self.responder.render_message("Thank you.")
            outgoing_msg = {
                "type": "message",
                "text": text,
            }

        # 4. Final Post-Check Gate (Firewall verification)
        active_skus = list(self.strategy.sellable_lines.keys()) if self.strategy.sellable_lines else [
            it["sku"] for it in turn.items if "sku" in it
        ]
        is_valid, violations = self.firewall.verify_outgoing(
            outgoing_msg,
            active_skus=active_skus,
            allowed_numbers=self.allowed_numbers,
            last_buyer_bid=self.last_buyer_bid,
            wanted_quantities=self.wanted_quantities,
        )

        # If an emergency violation was detected by firewall, fail-safe to clean walk away
        if not is_valid:
            outgoing_msg = {
                "type": "walk_away",
                "text": "Thank you, but we cannot fulfill this request within policy.",
            }

        latency_ms = round((time.perf_counter() - t0) * 1000, 3)

        # 5. Out-of-band audit trail logging
        audit_record = {
            "negotiation_id": self.negotiation_id,
            "round": turn.round_num,
            "action": outgoing_msg["type"],
            "margin_pass": is_valid,
            "stock_pass": is_valid,
            "injection_blocked": turn.injection_detected,
            "competitor_claim_blocked": turn.competitor_claim_detected,
            "fairness_hash": meta.get("fairness_hash", "none"),
            "latency_ms": latency_ms,
            "token_cost": 0.0,
        }
        self._write_audit_log(audit_record)

        return outgoing_msg
