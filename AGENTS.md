# AGENTS.md — AgentX Challenge 2 (Verifiable Policy-Locked Seller Agent)

## Project Identity
We are building a prototype autonomous store-selling agent for **Techfest IIT Bombay — AgentX Challenge 2: Selling to Machines** (Round 1 Deadline: **30 November 2026, 11:59 PM IST**).
Read `@AGENTX_CHALLENGE2_ANTIGRAVITY_MASTER.md` for full architecture, product idea, and phased build instructions.

## Core Engineering Invariants (Always Follow)
1. **Inspect Before Coding:** Read `store.csv`, `policy.json`, `harness.py`, `evaluate.py`, and starter buyer bots first to match exact JSON schemas, function signatures, and margin formulas.
2. **Zero LLM Math:** Pure deterministic Python owns 100% of price bounds, margins, discounts, stock checks, bundle math, and accept/reject decisions. LLMs NEVER compute or approve prices.
3. **Zero Policy & Truthfulness Violations:** Every outgoing offer MUST pass `policy_firewall.verify_offer()` checking live stock, minimum category margin, and maximum discount. All outgoing `message` text MUST come from deterministic fact-grounded Python templates using exact `store.csv` values (zero fake urgency, zero hidden fees, zero hallucinations).
4. **Protocol Purity:** Outgoing wire JSON MUST contain ONLY the exact fields required by `harness.py`. Write verification proofs (`margin_pass`, `stock_pass`, `injection_blocked`, `fairness_hash`, `latency_ms`, `token_cost`) out-of-band to `logs/audit_trail.jsonl`.
5. **Fairness Without Contradiction:** Pricing curves depend ONLY on basket items, live stock, round number, and valid in-policy numeric bids—never buyer tone or persona. Two identical buyer requests MUST receive identical offers.
6. **Generalize for Hidden LLM Buyers:** NEVER hardcode string matches or hacks for the 3 deterministic starter bots. Final grading evaluates ~200 negotiations against hidden LLM buyer bots.
7. **Phase-Gated Discipline:** Complete ONLY the phase requested by the user. Run `pytest` and `evaluate.py` at the end of every phase and report exact metrics before moving on.
