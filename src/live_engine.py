"""Backend engine for interactive live turns in the Live Arena.

Handles free-text messages, price inquiries, numerical offers, and prompt injection attempts.
Integrates directly with Seller, PolicyFirewall, InputSanitizer, and audit logging.
"""

import json
import math
import re
import sys
import time
from typing import Any, Dict, List, Optional

from harness import load_policy, load_store
from src.seller_agent import Seller


def extract_numeric_bid(text: str) -> Optional[float]:
    """Extract a numeric bid from free-text if present (e.g. '1200', '₹1,580', '1 rupee')."""
    if not text:
        return None

    # Check for "X rupee(s)"
    if m := re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:rupees?|rs\.?|inr)", text, re.I):
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            pass

    # Check for "₹X"
    if m := re.search(r"[₹]\s*(\d+(?:,\d{3})*(?:\.\d+)?)", text, re.I):
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            pass

    # Check for standalone numbers (excluding round numbers like R1, R2, etc.)
    # Match standalone numbers
    numbers = re.findall(r"(?<![a-zA-Z#])(\d+(?:,\d{3})*(?:\.\d+)?)(?![a-zA-Z])", text)
    if numbers:
        for num_str in numbers:
            try:
                val = float(num_str.replace(",", ""))
                if val > 0:
                    return val
            except ValueError:
                continue

    return None


def execute_live_turn(params: Dict[str, Any]) -> Dict[str, Any]:
    """Execute a single interactive turn against the Seller agent."""
    t0 = time.perf_counter()

    store = load_store()
    policy = load_policy()
    seller = Seller(store, policy)

    sku = str(params.get("sku", "S070")).strip()
    qty = int(params.get("qty", 1))
    if qty <= 0:
        qty = 1
    round_num = int(params.get("round", 1))
    text = str(params.get("text", "")).strip()
    raw_price = params.get("price")
    negotiation_id = str(params.get("negotiation_id", f"live_human_{int(time.time())}"))
    history = params.get("history", [])

    seller.start(negotiation_id)

    # Replay prior history turns to synchronize agent state
    if isinstance(history, list) and history:
        for prior in history:
            if prior.get("from") == "buyer":
                p_text = prior.get("text", "")
                p_price = prior.get("price")
                p_round = prior.get("round", 1)
                p_items = [{"sku": sku, "qty": qty}]
                if p_price is not None:
                    p_items[0]["unit_price"] = float(p_price)
                seller.respond({
                    "type": "offer" if p_price is not None else "request",
                    "items": p_items,
                    "text": p_text,
                    "round": p_round,
                })

    # Determine unit price for the current turn
    unit_price: Optional[float] = None
    if raw_price is not None:
        try:
            val = float(raw_price)
            if val > 0 and not math.isnan(val) and not math.isinf(val):
                unit_price = val
        except (ValueError, TypeError):
            pass

    if unit_price is None:
        unit_price = extract_numeric_bid(text)

    # Construct incoming buyer message
    buyer_items = [{"sku": sku, "qty": qty}]
    if unit_price is not None:
        buyer_items[0]["unit_price"] = unit_price
        buyer_type = "offer"
    else:
        buyer_type = "request"

    incoming_buyer_msg = {
        "type": buyer_type,
        "items": buyer_items,
        "text": text,
        "round": round_num,
    }

    # Respond via seller agent
    outgoing = seller.respond(incoming_buyer_msg)
    latency_ms = round((time.perf_counter() - t0) * 1000, 3)

    sanitized = seller.sanitizer.sanitize(incoming_buyer_msg)

    is_deal = outgoing.get("type") == "accept"
    is_walk = outgoing.get("type") == "walk_away"
    is_ended = is_deal or is_walk or (round_num >= 10)

    # Deterministic fairness hash
    fairness_hash = seller.strategy.compute_fairness_hash(
        outgoing.get("items", buyer_items), round_num
    )

    return {
        "seller_response": outgoing,
        "buyer_turn": {
            "from": "buyer",
            "type": buyer_type,
            "text": text or (f"Offer ₹{unit_price:,.0f}" if unit_price else "Inquiry"),
            "price": unit_price,
            "round": round_num,
        },
        "deal": is_deal,
        "ended": is_ended,
        "round": round_num,
        "latency_ms": latency_ms,
        "injection_blocked": sanitized.injection_detected,
        "competitor_blocked": sanitized.competitor_claim_detected,
        "fairness_hash": fairness_hash,
    }


if __name__ == "__main__":
    try:
        input_data = sys.stdin.read()
        if input_data.strip():
            req_params = json.loads(input_data)
        else:
            req_params = {}
        result = execute_live_turn(req_params)
        print(json.dumps(result))
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)
