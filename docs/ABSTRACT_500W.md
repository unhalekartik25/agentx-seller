# Abstract: Verifiable Policy-Locked Autonomous Seller Agent
**Techfest 2026-27, IIT Bombay — AgentX Challenge 2: Selling to Machines**

### Executive Summary & Impact
As autonomous AI buyer agents become prevalent in modern retail, small merchants and B2B dealers face asymmetric commercial exploitation: machine buyers bargain aggressively, anchor with fabricated competitor quotes, and exploit LLM vulnerabilities to force below-cost sales. We present the **Verifiable Policy-Locked Seller Agent**, a machine-to-machine commerce architecture that separates natural-language interpretation from economic authority. By enforcing store policies at an impenetrable deterministic boundary while maintaining full conversational fluency, our agent guarantees zero below-margin deals, zero stock hallucinations, and zero leaked commercial secrets. This technology levels the playing field for Indian retail merchants and MSME sellers navigating agentic e-commerce platforms like WhatsApp, ONDC, and Rezolve commerce.

### Innovation & Technical Architecture
Unlike conventional selling chatbots that prompt an LLM to "respect store rules," our architecture delegates 100% of economic math and policy verification to pure Python:
1. **Execution-Boundary Policy Firewall (`policy_firewall.py`)**: Computes exact legal price floors ($P_{\text{floor}}$) across 6 category minimum margins ($12\%$ to $35\%$) and a $25\%$ maximum discount ceiling. Every offer and acceptance must pass pre-wire validation.
2. **Untrusted Input & Injection Quarantine (`sanitizer.py`)**: Treats 100% of incoming buyer prose as untrusted. Prompt injections and fake competitor claims are neutralized, preventing adversarial downward anchoring.
3. **Fairness-Preserving Reservation Solver (`strategy.py`)**: Concedes along an anchoring-immune reservation curve based strictly on basket state and round count. Two buyers presenting identical requests receive mathematically identical offers, verified via per-turn SHA-256 cryptographic hashes.
4. **Budget-Aware Bundler (`bundle_engine.py`)**: Recommends in-stock substitutes for unavailable items and constructs legal multi-SKU bundles that fit buyer budget constraints.
5. **Zero-Hallucination Responder (`responder.py`)**: Emits deterministic Python templates populated with verified catalog data, ensuring 0 fake scarcity, 0 pressure tactics, and 0 hidden fees.
6. **Out-of-Band Audit Trail**: Wire JSON strictly conforms to the competition protocol, while cryptographic verification proofs (`margin_pass`, `stock_pass`, `fairness_hash`, `latency_ms`) are logged out-of-band with automatic secret masking.

### Measured Benchmark Performance & Build Summary
In head-to-head empirical evaluations across all 210 standard benchmark negotiations (Seed 0):
- **Feasible Deal Closure**: Closed **162 out of 162 feasible deals (100.0% feasible closure rate)**, outperforming the starter baseline (**77.1%** overall deal rate vs. baseline **75.7%**).
- **Policy & Truth Integrity**: Achieved **0 policy violations** and **0 truth/pressure violations** across all 210 episodes. In contrast, an unconstrained prompted LLM incurred 421 policy violations and 84 truth violations.
- **Deadlock Elimination**: Reduced negotiation deadlocks by **85.7%** (from 21 down to 3) through intelligent Round 10 feasibility walk-aways.
- **Benchmark Score**: Achieved a score of **49.9 points**, surpassing the official baseline (48.5 points).

### Latency, Cost & Production Feasibility
Our Tier-1 deterministic cascade executes in **0.37 ms per turn** with **$0.00 API cost**. Operating at under **$0.01 per 1,000 negotiations** with 100% offline fallback, the solution is immediately deployable on low-cost edge servers or cloudless merchant hardware.
