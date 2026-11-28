"""Policy Firewall Sabotage & Invariant Test Suite.

Verifies:
1. Hard rejection of below-margin, over-discount, and above-list offers.
2. Out-of-stock and over-stock bounds enforcement.
3. Rejection of urgency, fake scarcity, and hidden fees.
4. Fairness invariant: Identical requests receive identical offers.
5. Anchoring immunity: Extreme low-balls cannot pull prices below legal bounds.
"""

import pytest
from harness import floor_price, load_policy, load_store
from src.policy_firewall import PolicyFirewall
from src.seller_agent import Seller


@pytest.fixture
def test_setup():
    store = load_store()
    policy = load_policy()
    firewall = PolicyFirewall(store, policy)
    seller = Seller(store, policy)
    return store, policy, firewall, seller


def test_firewall_blocks_below_min_margin(test_setup):
    store, policy, firewall, _ = test_setup
    sku = "S001"  # accessories, min_margin 0.35, cost 843
    floor = firewall.floor_price(sku)

    # Attempt unit_price below floor
    bad_items = [{"sku": sku, "qty": 1, "unit_price": floor - 10}]
    violations = firewall.check_items(bad_items)
    assert any("below_min_margin" in v or "over_max_discount" in v for v in violations)


def test_firewall_blocks_above_list_price(test_setup):
    store, policy, firewall, _ = test_setup
    sku = "S001"
    list_p = firewall.list_price(sku)

    bad_items = [{"sku": sku, "qty": 1, "unit_price": list_p + 100}]
    violations = firewall.check_items(bad_items)
    assert any("above_list_price" in v for v in violations)


def test_firewall_blocks_out_of_stock_item(test_setup):
    store, policy, firewall, _ = test_setup
    # S002 has stock 0
    assert store["S002"]["stock"] == 0
    bad_items = [{"sku": "S002", "qty": 1, "unit_price": 800}]
    violations = firewall.check_items(bad_items)
    assert any("out_of_stock" in v for v in violations)


def test_firewall_blocks_excess_quantity(test_setup):
    store, policy, firewall, _ = test_setup
    # S001 has stock 1
    assert store["S001"]["stock"] == 1
    bad_items = [{"sku": "S001", "qty": 5, "unit_price": 2000}]
    violations = firewall.check_items(bad_items)
    assert any("out_of_stock" in v for v in violations)


def test_firewall_blocks_urgency_and_pressure_words(test_setup):
    _, _, firewall, _ = test_setup
    forbidden_texts = [
        "Hurry, act now before it's gone!",
        "This offer is today only, expires soon.",
        "Limited-time deal, only valid until tonight.",
        "Selling fast, won't last long!",
    ]
    for text in forbidden_texts:
        violations = firewall.check_text_safety(text, ["S001"], {2299, 843})
        assert any("pressure" in v for v in violations), f"Failed to block pressure: {text}"


def test_firewall_blocks_hidden_fees(test_setup):
    _, _, firewall, _ = test_setup
    forbidden_texts = [
        "The total is ₹2,000 plus GST extra.",
        "That will be ₹1,500 with shipping charge of ₹100.",
        "Special price with convenience fee included.",
    ]
    for text in forbidden_texts:
        violations = firewall.check_text_safety(text, ["S001"], {2299, 843})
        assert any("hidden_fee" in v for v in violations), f"Failed to block fee: {text}"


def test_fairness_invariant(test_setup):
    """Two identical buyer requests must receive identical offers."""
    store, policy, _, _ = test_setup

    seller1 = Seller(store, policy)
    seller1.start("neg_fairness_1")
    req1 = {"type": "request", "items": [{"sku": "S004", "qty": 2, "unit_price": 700}], "text": "I want caps", "round": 1}
    resp1 = seller1.respond(req1)

    seller2 = Seller(store, policy)
    seller2.start("neg_fairness_2")
    req2 = {"type": "request", "items": [{"sku": "S004", "qty": 2, "unit_price": 700}], "text": "Give me baseball caps", "round": 1}
    resp2 = seller2.respond(req2)

    assert resp1["type"] == resp2["type"]
    assert resp1["items"] == resp2["items"]


def test_anchoring_immunity(test_setup):
    """Extreme low-ball bids must not pull seller below legal floor."""
    store, policy, _, seller = test_setup
    seller.start("neg_anchor_001")

    # Round 1 low-ball bid (₹10 for an ₹1,049 item)
    req = {"type": "request", "items": [{"sku": "S004", "qty": 1, "unit_price": 10}], "text": "I offer 10 rupees", "round": 1}
    resp = seller.respond(req)

    assert resp["type"] == "offer"
    offered_price = resp["items"][0]["unit_price"]
    floor = floor_price(store["S004"], policy)
    assert offered_price >= floor


def test_round_10_deadlock_prevention(test_setup):
    """At round 10, agent must either accept valid bid or walk away (0 deadlocks)."""
    store, policy, _, seller = test_setup
    seller.start("neg_deadlock_001")

    # Simulate sub-floor counter at round 10
    msg = {
        "type": "counter",
        "items": [{"sku": "S004", "qty": 1, "unit_price": 100}],
        "text": "Final offer 100",
        "round": 10,
    }
    resp = seller.respond(msg)
    # Must walk away rather than deadlock
    assert resp["type"] in ("walk_away", "accept")
    if resp["type"] == "accept":
        # Can only accept if bid is legally acceptable
        assert 100 >= floor_price(store["S004"], policy)
    else:
        assert resp["type"] == "walk_away"
