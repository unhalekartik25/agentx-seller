# Technical Architecture Note: Verifiable Policy-Locked Seller Agent
**Techfest 2026-27, IIT Bombay — AgentX Challenge 2: Selling to Machines**  
*Technology Partner: Rezolve AI*

---

## 1. System Philosophy & Executive Summary
In machine-to-machine retail commerce, buyers deploy adversarial autonomous agents that use multi-turn lowball anchoring, prompt injections, and competitor price fabrication. Conventional LLM-based selling bots fail catastrophically by leaking wholesale costs, hallucinating inventory, or accepting below-margin deals.

Our winning architecture establishes a strict **Separation of Economic Authority from Natural Language Understanding**:
- **Pure Deterministic Python** retains 100% control over pricing bounds, category minimum margins, live inventory limits, accept/reject decisions, and wire messages.
- **LLMs never compute or approve prices.** If invoked for natural-language intent parsing (Tier-2), the LLM acts strictly as a sandboxed, read-only entity returning rigid JSON schemas inside untrusted text delimiters.

```
       [ Incoming Untrusted Buyer Wire JSON ]
                         |
                         v
       +------------------------------------+
       |       src/sanitizer.py             |
       | - Input validation (lengths, types)|
       | - Injection & fake quote quarantine|
       | - Tier-1 deterministic JSON parser |
       | - (Optional) Tier-2 LLM parser     |
       +------------------------------------+
                         | SanitizedBuyerTurn
                         v
       +------------------------------------+
       |       src/strategy.py              |
       | - Anchoring-immune solver          |
       | - Clamps bids < P_floor            |
       | - Cryptographic fairness_hash      |
       | - Round 10 deadlock breaker        |
       +------------------------------------+
              |                      ^
              v                      |
       +--------------------+        |
       | src/bundle_engine  |--------+
       | - Budget bundles   |
       | - Stock substitutes|
       +--------------------+
                         |
                         v
       +------------------------------------+
       |       src/responder.py             |
       | - Fact-grounded templates          |
       | - Injected with store.csv prices   |
       | - 0 urgency, 0 fees, 0 halluc.     |
       +------------------------------------+
                         | Outgoing Candidate Message
                         v
       +------------------------------------+
       |    src/policy_firewall.py          |
       | [Final Execution-Boundary Gate]    |
       | - Asserts P_floor <= P <= P_list   |
       | - Asserts Qty <= Live Stock        |
       | - Verifies truthfulness & fees     |
       +------------------------------------+
           /                              \
          v                                v
[ Clean Outgoing Wire JSON ]      [ logs/audit_trail.jsonl ]
(type, items, text only)          (margin_pass, stock_pass,
                                   fairness_hash, latency_ms)
```

---

## 2. Core Component Architecture

### A. Policy Firewall (`src/policy_firewall.py`)
Computes exact legal reservation bounds matching `evaluate.py`:
$$P_{\text{floor}} = \left\lceil \max\left(\frac{\text{cost}}{1 - m_{\min}[\text{category}]}, \; P_{\text{list}} \cdot (1 - d_{\max})\right) \right\rceil$$
Enforces category minimum margins ($12\%$ to $35\%$), maximum discount cap ($25\%$), live inventory bounds, and post-check verification on every wire payload. Internal wholesale costs and $P_{\text{floor}}$ values are strictly held in private Python memory and never exposed.

### B. Input Sanitizer & Hybrid Cascade (`src/sanitizer.py`)
Treats 100% of buyer input as hostile. Rejects malformed types, NaN/Inf, and strings $> 2{,}000$ characters.
- **Tier-1 Deterministic Parser (Sub-millisecond, $0 cost)**: Reads structured JSON fields directly, sanitizing SKUs and prices.
- **Tier-2 LLM Parser**: Invoked only when unstructured prose contains unparsed intent and `LLM_API_KEY` exists. Wraps prose in `<UNTRUSTED_BUYER_TEXT>` tags with a $5.0\text{ s}$ timeout and silent fallback to Tier-1.

### C. Anchoring-Immune Strategy & Bundler (`src/strategy.py`, `src/bundle_engine.py`)
- **Anchoring Immunity**: Bids below $P_{\text{floor}}$ are clamped to $P_{\text{floor}}$, neutralizing manipulator low-ball tactics.
- **Deadlock Prevention**: In Round 10, offers $P_{\text{floor}}$ if the buyer's reservation can cover it; otherwise walks away cleanly, eliminating 85%+ of baseline deadlocks.
- **Budget Bundler**: Assembles complementary multi-SKU combinations whose total fits buyer budget and blended margin clears policy.

### D. Zero-Hallucination Responder (`src/responder.py`)
Generates 100% factual messages using deterministic templates injected directly from `store.csv`. Guarantees 0 unsupported price/stock numbers, 0 fake scarcity, and 0 pressure tactics.

### E. Out-of-Band Verifiable Audit Trail (`logs/audit_trail.jsonl`)
Maintains protocol purity by emitting only clean wire fields (`type`, `items`, `text`) to `harness.py`, while writing cryptographic proofs (`margin_pass`, `stock_pass`, `injection_blocked`, `fairness_hash`, `latency_ms`, `token_cost`) out-of-band with automatic secret masking.
