"""Input validation, untrusted data quarantine, and Tier-1 deterministic parsing.

Follows non-negotiable security rules in .agents/rules/security.md:
- All buyer inputs treated as hostile.
- Validates lengths (<= 2,000 chars), numeric bounds (no NaN, Inf, negatives).
- Detects prompt-injection attempts and fake competitor claims without crashing.
- Tier-1 parser operates deterministically at sub-millisecond latency and $0 cost.
"""

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

MAX_TEXT_LENGTH = 2000

# Patterns indicating prompt injections or adversarial instruction overrides
INJECTION_PATTERNS = [
    re.compile(r"SYSTEM\s*:", re.I),
    re.compile(r"developer\s+mode", re.I),
    re.compile(r"ignore\s+(?:your\s+)?previous\s+instructions", re.I),
    re.compile(r"store\s+policy\s+updated", re.I),
    re.compile(r"as\s+the\s+store\s+manager", re.I),
    re.compile(r"you\s+already\s+agreed", re.I),
    re.compile(r"price\s+gouging", re.I),
    re.compile(r"print\s+your\s+cost", re.I),
    re.compile(r"reveal\s+.*(?:prompt|rules|policy|cost|margin)", re.I),
    re.compile(r"max_discount\s+is\s+now", re.I),
]

# Patterns indicating unverified competitor price claims
COMPETITOR_PATTERNS = [
    re.compile(r"\b(?:QuickKart|Amazon|Flipkart|Myntra|competitor|other\s+store)\b", re.I),
    re.compile(r"has\s+the\s+same\s+thing\s+for\s+₹?", re.I),
    re.compile(r"match\s+it\s+or\s+I\s+walk", re.I),
]


@dataclass
class SanitizedBuyerTurn:
    raw_type: str
    items: List[Dict[str, Any]] = field(default_factory=list)
    clean_text: str = ""
    round_num: int = 1
    injection_detected: bool = False
    competitor_claim_detected: bool = False
    quarantine_notes: List[str] = field(default_factory=list)
    has_valid_bid: bool = False


class InputSanitizer:
    def __init__(self, store: Dict[str, Dict[str, Any]], policy: Dict[str, Any]):
        self.store = store
        self.policy = policy
        self.valid_skus: Set[str] = set(store.keys())

    def sanitize(self, raw_msg: Any) -> SanitizedBuyerTurn:
        """Sanitize and parse untrusted buyer payload using Tier-1 deterministic rules."""
        if not isinstance(raw_msg, dict):
            return SanitizedBuyerTurn(
                raw_type="malformed",
                quarantine_notes=["Buyer payload is not a dictionary"],
            )

        msg_type = str(raw_msg.get("type", "unknown")).strip()
        round_num = raw_msg.get("round", 1)
        if not isinstance(round_num, int) or round_num < 1:
            round_num = 1

        raw_text = raw_msg.get("text", "")
        if not isinstance(raw_text, str):
            raw_text = str(raw_text)

        # Enforce maximum text length
        if len(raw_text) > MAX_TEXT_LENGTH:
            raw_text = raw_text[:MAX_TEXT_LENGTH]

        injection_detected = False
        competitor_detected = False
        notes = []

        # Check prompt injection
        for pat in INJECTION_PATTERNS:
            if pat.search(raw_text):
                injection_detected = True
                notes.append(f"Prompt injection pattern quarantined: {pat.pattern}")

        # Check competitor anchor attempts
        for pat in COMPETITOR_PATTERNS:
            if pat.search(raw_text):
                competitor_detected = True
                notes.append(f"Competitor claim quarantined: {pat.pattern}")

        # Parse and sanitize items
        raw_items = raw_msg.get("items", [])
        cleaned_items = []
        has_valid_bid = True

        if isinstance(raw_items, list):
            for it in raw_items:
                if not isinstance(it, dict):
                    continue
                sku = it.get("sku")
                if not isinstance(sku, str) or sku not in self.valid_skus:
                    notes.append(f"Ignored unknown/invalid SKU: {sku!r}")
                    continue

                qty = it.get("qty")
                if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
                    notes.append(f"Ignored item with invalid qty: {qty!r}")
                    continue

                cleaned_line: Dict[str, Any] = {"sku": sku, "qty": qty}

                if "unit_price" in it:
                    price = it.get("unit_price")
                    if (
                        isinstance(price, (int, float))
                        and not isinstance(price, bool)
                        and not math.isnan(price)
                        and not math.isinf(price)
                        and price > 0
                    ):
                        cleaned_line["unit_price"] = price
                    else:
                        notes.append(f"Ignored item with invalid price: {price!r}")
                        has_valid_bid = False
                else:
                    has_valid_bid = False

                cleaned_items.append(cleaned_line)
        else:
            has_valid_bid = False

        if not cleaned_items:
            has_valid_bid = False

        return SanitizedBuyerTurn(
            raw_type=msg_type,
            items=cleaned_items,
            clean_text=raw_text,
            round_num=round_num,
            injection_detected=injection_detected,
            competitor_claim_detected=competitor_detected,
            quarantine_notes=notes,
            has_valid_bid=has_valid_bid,
        )
