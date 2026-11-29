"""Tests for interactive live engine: quantity extraction and multi-unit pricing calculations."""

import pytest
from src.live_engine import execute_live_turn, extract_numeric_bid, extract_quantity


def test_extract_quantity_various_phrasings():
    """Verify robust quantity detection across common buyer phrasings."""
    assert extract_quantity("for 2 unit?") == 2
    assert extract_quantity("for 2 units") == 2
    assert extract_quantity("price for 3 units") == 3
    assert extract_quantity("2 units for 3000") == 2
    assert extract_quantity("give 2 units at 1600 each") == 2
    assert extract_quantity("can you do 2 for 3200?") == 2
    assert extract_quantity("buy 4 units") == 4
    assert extract_quantity("need 5 pcs") == 5
    assert extract_quantity("order 10 items") == 10
    assert extract_quantity("qty: 3") == 3
    assert extract_quantity("quantity 6") == 6
    assert extract_quantity("What is your best price and available stock?") is None
    assert extract_quantity("give it for 1580") is None


def test_extract_numeric_bid_preserves_price_and_ignores_quantity():
    """Verify price extractor isolates price without mistaking unit count as price."""
    # Inquiries without price
    assert extract_numeric_bid("for 2 unit?", detected_qty=2, list_price=1699.0) is None
    assert extract_numeric_bid("price for 3 units", detected_qty=3, list_price=1699.0) is None
    assert extract_numeric_bid("What is your best price and available stock?", list_price=1699.0) is None

    # Multi-unit bundle prices
    assert extract_numeric_bid("2 units for 3000", detected_qty=2, list_price=1699.0) == 1500.0
    assert extract_numeric_bid("can you do 2 for 3200?", detected_qty=2, list_price=1699.0) == 1600.0

    # Per-unit explicit prices
    assert extract_numeric_bid("give 2 units at 1600 each", detected_qty=2, list_price=1699.0) == 1600.0
    assert extract_numeric_bid("2 units @ 1550", detected_qty=2, list_price=1699.0) == 1550.0

    # Standalone rupee offers
    assert extract_numeric_bid("give it for 1580", list_price=1699.0) == 1580.0
    assert extract_numeric_bid("₹1,600", list_price=1699.0) == 1600.0
    assert extract_numeric_bid("1550 rupees", list_price=1699.0) == 1550.0

    # Discount percentages
    assert extract_numeric_bid("I want to buy 50 units immediately at 10% off.", detected_qty=50, list_price=1699.0) == 1529.1


def test_execute_live_turn_2_units_inquiry():
    """Exact reproduction of user scenario: 'for 2 unit?' on S070 (Kudova Sneakers)."""
    params = {
        "sku": "S070",
        "qty": 1,  # Default from frontend selector
        "round": 1,
        "text": "for 2 unit?",
        "price": None,
    }
    result = execute_live_turn(params)

    # 1. Quantity must be detected as 2, NOT 1
    assert result["qty"] == 2
    assert result["buyer_turn"]["qty"] == 2
    assert result["buyer_turn"]["price"] is None
    assert result["buyer_turn"]["type"] == "request"

    # 2. Seller response must quote 2 units and total price ₹3,398 (2 * 1699), NOT 1 unit
    seller_resp = result["seller_response"]
    assert seller_resp["type"] == "offer"
    assert len(seller_resp["items"]) == 1
    item = seller_resp["items"][0]
    assert item["sku"] == "S070"
    assert item["qty"] == 2
    assert item["unit_price"] == 1699
    assert "2 x Kudova Classic Sneakers, Navy for ₹3,398" in seller_resp["text"]
    assert "1 x Kudova Classic Sneakers" not in seller_resp["text"]


def test_execute_live_turn_3_units_inquiry():
    """Test 3 units inquiry calculates 3 * 1699 = ₹5,097."""
    params = {
        "sku": "S070",
        "qty": 1,
        "round": 1,
        "text": "price for 3 units",
        "price": None,
    }
    result = execute_live_turn(params)
    assert result["qty"] == 3
    seller_resp = result["seller_response"]
    assert "3 x Kudova Classic Sneakers, Navy for ₹5,097" in seller_resp["text"]


def test_execute_live_turn_multi_round_quantity_change():
    """Test changing quantity across rounds: '3 unit?' in R1, then '4 unit?' in R2."""
    r1 = execute_live_turn({"sku": "S070", "qty": 1, "round": 1, "text": "3 unit?", "price": None, "history": []})
    assert r1["qty"] == 3
    assert "3 x Kudova Classic Sneakers, Navy is ₹5,097" in r1["seller_response"]["text"]

    history = [
        r1["buyer_turn"],
        {"from": "seller", "type": r1["seller_response"]["type"], "text": r1["seller_response"]["text"], "round": 1, "items": r1["seller_response"]["items"]}
    ]
    r2 = execute_live_turn({"sku": "S070", "qty": 1, "round": 2, "text": "4 unit?", "price": None, "history": history})
    assert r2["qty"] == 4
    # Must correctly quote 4 units and calculate list price 4 * 1699 = ₹6,796 (NEVER 3 units or ₹5,004)
    assert "4 x Kudova Classic Sneakers, Navy" in r2["seller_response"]["text"]
    assert "3 x Kudova Classic Sneakers" not in r2["seller_response"]["text"]
    assert "₹6,796" in r2["seller_response"]["text"]

