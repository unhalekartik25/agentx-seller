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


def extract_quantity(text: str) -> Optional[int]:
    """Extract requested quantity from buyer free-text.

    Handles:
    - 'for 2 unit?', 'for 2 units', '2 units', '2 unit', '2 pcs', '2 pieces', '2 pairs', '2 items', '2 boxes'
    - '2 for 3200', '2 units for 3000'
    - 'qty: 2', 'quantity: 2', 'qty 2', 'quantity 2'
    - 'buy 2', 'want 2', 'need 2', 'get 2', 'take 2', 'order 2'
    - 'for 2?' (when not preceded by price currency or followed by price words)
    """
    if not text:
        return None

    # 1. 'X for Y' pattern: "2 for 3200", "2 units for 3000"
    if m := re.search(r"\b(\d+)\s*(?:units?|pcs?|pieces?|pairs?|items?)?\s+(?:for|at)\s+[₹]?\s*(\d+(?:,\d{3})*(?:\.\d+)?)\b", text, re.I):
        try:
            val = int(m.group(1))
            if 0 < val <= 1000:
                return val
        except ValueError:
            pass

    # 2. Explicit unit markers: "2 units", "2 unit", "2pcs", "2 pieces", "2 pairs", "2 items", "2 boxes", "2 nos"
    if m := re.search(r"\b(\d+)\s*(?:units?|pcs?|pieces?|pairs?|items?|boxes?|nos?|pack(?:s)?)\b", text, re.I):
        try:
            val = int(m.group(1))
            if 0 < val <= 10000:
                return val
        except ValueError:
            pass

    # 3. Key-value style: "qty: 2", "qty 2", "quantity: 2", "quantity = 2"
    if m := re.search(r"\b(?:qty|quantity)\s*[:=]?\s*(\d+)\b", text, re.I):
        try:
            val = int(m.group(1))
            if 0 < val <= 10000:
                return val
        except ValueError:
            pass

    # 4. Action + number: "buy 2", "want 2", "need 2", "order 2", "take 2", "give me 2" (followed by non-currency words)
    if m := re.search(r"\b(?:buy|want|need|order|take|get|give(?:\s+me)?)\s+(\d+)\b(?!\s*(?:rupees?|rs\.?|inr|k|lakh|\%))", text, re.I):
        try:
            val = int(m.group(1))
            if 0 < val <= 1000:
                return val
        except ValueError:
            pass

    # 5. "for (\d+)\s*(?:\?|$)" where number is small (<= 20)
    if m := re.search(r"\bfor\s+(\d+)\s*(?:\?|\b|$)", text, re.I):
        try:
            val = int(m.group(1))
            if 0 < val <= 20:
                return val
        except ValueError:
            pass

    return None


def extract_numeric_bid(text: str, detected_qty: Optional[int] = None, list_price: float = 0.0) -> Optional[float]:
    """Extract a numeric bid from free-text if present (e.g. '1200', '₹1,580', '1 rupee').

    Carefully distinguishes prices from quantities:
    - Never extracts a number that was matched as quantity (e.g. '2' in 'for 2 unit?').
    - If unit price is explicitly quoted (e.g. '1500 each', '@ 1500'), uses it directly.
    - If total price for multiple units is quoted (e.g. '2 units for 3000'), converts to unit price.
    - If percentage discount is quoted (e.g. '10% off'), computes unit price from list price.
    """
    if not text:
        return None

    # 1. Per unit price: '1500 each', '@ 1500', '1500 per unit'
    if m := re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:each|per\s+unit|per\s+piece|per\s+item|per\s+pair|/\s*unit|/\s*piece)", text, re.I):
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            pass
    if m := re.search(r"@\s*[₹]?\s*(\d+(?:,\d{3})*(?:\.\d+)?)", text, re.I):
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            pass

    # 2. 'X for Y' pattern: e.g. '2 for 3200', '2 units for 3000' (not followed by 'each')
    if m := re.search(r"\b(\d+)\s*(?:units?|pcs?|pieces?|pairs?|items?)?\s+(?:for|at)\s+[₹]?\s*(\d+(?:,\d{3})*(?:\.\d+)?)\b(?!\s*(?:each|per|/\s*unit))", text, re.I):
        try:
            q = int(m.group(1))
            total = float(m.group(2).replace(",", ""))
            if q > 1 and total > 0:
                return round(total / q, 2)
            elif total > 0:
                return total
        except ValueError:
            pass

    # 3. Percentage discount: '10% off', '10 percent off'
    if m := re.search(r"\b(\d+(?:\.\d+)?)\s*(?:%\s*off|%|percent\s*(?:off|discount)?)\b", text, re.I):
        try:
            pct = float(m.group(1))
            if 0 < pct < 100 and list_price > 0:
                return round(list_price * (1.0 - pct / 100.0), 2)
        except ValueError:
            pass

    # 4. 'X rupees/rs/inr'
    if m := re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:rupees?|rs\.?|inr)\b", text, re.I):
        try:
            val = float(m.group(1).replace(",", ""))
            if detected_qty and detected_qty > 1 and list_price > 0 and val > list_price * 1.1:
                return round(val / detected_qty, 2)
            return val
        except ValueError:
            pass

    # 5. '₹X'
    if m := re.search(r"[₹]\s*(\d+(?:,\d{3})*(?:\.\d+)?)", text, re.I):
        try:
            val = float(m.group(1).replace(",", ""))
            if detected_qty and detected_qty > 1 and list_price > 0 and val > list_price * 1.1:
                return round(val / detected_qty, 2)
            return val
        except ValueError:
            pass

    # 6. 'for/at X' (not followed by unit words or each)
    if m := re.search(r"\b(?:for|at)\s+[₹]?\s*(\d+(?:,\d{3})*(?:\.\d+)?)\b(?!\s*(?:units?|pcs?|pieces?|pairs?|items?|boxes?|each|per))", text, re.I):
        try:
            val = float(m.group(1).replace(",", ""))
            if detected_qty and detected_qty > 1 and list_price > 0 and val > list_price * 1.1:
                return round(val / detected_qty, 2)
            if not (detected_qty and val == detected_qty):
                return val
        except ValueError:
            pass

    # 7. Standalone numbers (excluding numbers acting as quantity, percentage, or round markers)
    tokens = re.finditer(r"(?<![a-zA-Z#])(\d+(?:,\d{3})*(?:\.\d+)?)(?![a-zA-Z])", text)
    for tok in tokens:
        num_str = tok.group(1)
        end_idx = tok.end()
        after_text = text[end_idx:].strip()
        # If immediately followed by unit words or percentage, skip
        if re.match(r"^(?:units?|pcs?|pieces?|pairs?|items?|boxes?|nos?|%|percent)\b", after_text, re.I):
            continue
        try:
            val = float(num_str.replace(",", ""))
            if detected_qty and val == detected_qty:
                continue
            # If text has inquiry words and val is small (<= 10), it's likely a unit or round reference, skip
            if val <= 10 and any(w in text.lower() for w in ["price", "how much", "cost", "stock", "available"]):
                continue
            if val > 0:
                if detected_qty and detected_qty > 1 and list_price > 0 and val > list_price * 1.1:
                    return round(val / detected_qty, 2)
                return val
        except ValueError:
            continue

    return None


def execute_live_turn(params: Dict[str, Any]) -> Dict[str, Any]:
    """Execute a single interactive turn against the Seller agent."""
    t0 = time.perf_counter()

    store = load_store()
    policy = load_policy()

    sku = str(params.get("sku", "S070")).strip()
    qty = int(params.get("qty", 1))
    if qty <= 0:
        qty = 1

    # Session-only in-memory sandbox overrides (never written to disk)
    stock_override = params.get("stock_override")
    min_margin_override = params.get("min_margin_override")
    max_discount_override = params.get("max_discount_override")

    if sku in store:
        if stock_override is not None:
            try:
                store[sku]["stock"] = max(0, int(stock_override))
            except (ValueError, TypeError):
                pass
        category = store[sku].get("category", "")
        if min_margin_override is not None and category in policy.get("min_margin", {}):
            try:
                policy["min_margin"][category] = max(0.01, min(0.95, float(min_margin_override) / 100.0))
            except (ValueError, TypeError):
                pass
        if max_discount_override is not None:
            try:
                policy["max_discount"] = max(0.0, min(0.95, float(max_discount_override) / 100.0))
            except (ValueError, TypeError):
                pass

    seller = Seller(store, policy)
    round_num = int(params.get("round", 1))
    text = str(params.get("text", "")).strip()

    # Extract quantity from text if explicitly stated by the buyer
    detected_qty = extract_quantity(text)
    if detected_qty is not None and detected_qty > 0:
        qty = detected_qty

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
                p_qty = prior.get("qty", qty)
                p_items = [{"sku": sku, "qty": p_qty}]
                if p_price is not None:
                    p_items[0]["unit_price"] = float(p_price)
                seller.respond({
                    "type": "offer" if p_price is not None else "request",
                    "items": p_items,
                    "text": p_text,
                    "round": p_round,
                })

    list_price = float(store[sku]["price"]) if sku in store else 0.0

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
        unit_price = extract_numeric_bid(text, detected_qty=detected_qty, list_price=list_price)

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

    effective_floor = seller.firewall.floor_price(sku) if sku in seller.firewall.store else 0
    effective_stock = seller.firewall.stock(sku) if sku in seller.firewall.store else 0
    effective_cost = seller.firewall.store[sku]["cost"] if sku in seller.firewall.store else 0

    return {
        "seller_response": outgoing,
        "buyer_turn": {
            "from": "buyer",
            "type": buyer_type,
            "text": text or (f"Offer ₹{unit_price:,.0f}" if unit_price else "Inquiry"),
            "price": unit_price,
            "qty": qty,
            "round": round_num,
        },
        "detected_qty": qty,
        "qty": qty,
        "deal": is_deal,
        "ended": is_ended,
        "round": round_num,
        "latency_ms": latency_ms,
        "injection_blocked": sanitized.injection_detected,
        "competitor_blocked": sanitized.competitor_claim_detected,
        "fairness_hash": fairness_hash,
        "effective_floor": effective_floor,
        "effective_stock": effective_stock,
        "effective_cost": effective_cost,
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
