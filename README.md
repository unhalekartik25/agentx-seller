# Verifiable Policy-Locked Seller Agent
### Techfest 2026-27, IIT Bombay — AgentX Challenge 2: Selling to Machines
**Technology Partner:** Rezolve AI  
**Repository Identity:** Autonomous Store-Selling Agent Prototype

---

## 1. Overview & Problem Statement
In machine-to-machine retail commerce, buyers deploy adversarial AI bots that negotiate aggressively, anchor with fabricated competitor quotes, and exploit prompt injections to force below-cost sales. Standard LLM selling chatbots fail catastrophically by leaking internal wholesale costs, hallucinating inventory, and accepting below-margin deals.

This project delivers a **Deterministic-First, Policy-Locked Seller Agent** that strictly separates **natural language understanding** from **economic authority**:
- **Zero LLM Math**: 100% of price bounds, category margins, discounts, live stock checks, and accept/reject decisions are governed by pure deterministic Python.
- **Impenetrable Policy Firewall**: Outgoing offers are verified before wire transmission. $P_{\text{floor}}$ bounds and inventory limits are inviolable.
- **Anchoring Immunity & Fairness**: Bids below legal floors are clamped; identical buyer requests receive identical offers with verifiable SHA-256 fairness hashes.
- **Sub-Millisecond & Zero-Cost**: Sub-0.5 ms turn latency with zero API token cost on standard turns and full offline execution safety.

---

## 2. Directory Structure

```text
agentx-seller/
|-- .agents/rules/security.md        # Mandatory security & secret hygiene rules
|-- AGENTS.md                        # Core engineering invariants
|-- AGENTX_CHALLENGE2_ANTIGRAVITY_MASTER.md # Master competition blueprint
|-- agent_card.json                  # Machine-readable agent card (Stretch Goal)
|-- requirements.txt                 # Pinned minimal dependencies
|-- .env.example                     # Environment template (offline safe)
|-- .gitignore                       # Strict secret & cache exclusions
|-- README.md                        # Complete project documentation
|
|-- store.csv                        # Rezolve store catalog (100 products)
|-- policy.json                      # Category margins & discount rules
|-- harness.py                       # Turn-based negotiation harness
|-- evaluate.py                      # Official 200-negotiation benchmark runner
|-- example_seller.py                # Rezolve starter baseline seller
|-- buyers.py                        # Deterministic buyer bots (Coop, Hard, Manipulator)
|
|-- src/                             # Core Seller Agent Components
|   |-- config.py                    # Safe env loading & redact_secrets()
|   |-- policy_firewall.py           # Precomputed bounds & execution gate
|   |-- sanitizer.py                 # Untrusted data quarantine & Tier-1/Tier-2 parser
|   |-- strategy.py                  # Anchoring-immune solver & fairness hash
|   |-- bundle_engine.py             # Budget-aware bundles & substitute discovery
|   |-- responder.py                 # 100% fact-grounded templates
|   `-- seller_agent.py              # Main harness interface & audit logger
|
|-- tests/                           # Complete Verification Suite (21 tests)
|   |-- test_security_audit.py       # Secret scan, .gitignore, anti-leakage, offline
|   |-- test_firewall_sabotage.py    # Bounds violation, stock bounds, fee blocks
|   `-- test_strategy_edge.py        # Fairness, prompt injection, budget fit
|
|-- eval/                            # Evaluation & Red-Teaming
|   |-- redteam_buyers.py            # 3 agentic adversarial buyer bots
|   `-- run_ablation.py              # 3-way ablation benchmark runner
|
|-- demo_replay.py                   # Live color-coded terminal demo replay
|-- results/
|   |-- benchmark_summary.json       # Structured 3-way ablation metrics
|   `-- dev_transcripts.jsonl        # Public development set outputs
|-- docs/
|   |-- SCHEMA_NOTES.md              # Verified protocol & formula specifications
|   |-- ARCHITECTURE_1PAGE.md        # 1-page technical architecture note
|   `-- ABSTRACT_500W.md             # <=500 word submission abstract
`-- logs/
    `-- audit_trail.jsonl            # Out-of-band cryptographic proof trail
```

---

## 3. Quickstart & Setup

### Requirements
- Python 3.10+ (Standard library + lightweight dependencies)

### Installation
```bash
git clone <repository_url> agentx-seller
cd agentx-seller
pip install -r requirements.txt
```

### Environment Configuration
The agent runs **100% offline and policy-safe** without any API key. If you wish to enable Tier-2 LLM natural-language fallback parsing, copy `.env.example` to `.env`:
```bash
cp .env.example .env
# Edit .env and supply your LLM_API_KEY
```

---

## 4. How to Run & Reproduce Benchmarks

### 1. Run Complete Test Suite (100% Pass in ~0.1s)
```bash
python -m pytest -v
```

### 2. Run Official Benchmark on 210 Negotiations
```bash
python evaluate.py --seller src/seller_agent.py:Seller --n 210 --no-baseline
```

### 3. Run Full 3-Way Ablation Study
```bash
python eval/run_ablation.py
```
Outputs structured metrics to `results/benchmark_summary.json` and dev transcripts to `results/dev_transcripts.jsonl`.

### 4. Run Adversarial Red-Team Stress Test (150 Episodes)
```bash
python evaluate.py --seller src/seller_agent.py:Seller --buyers eval/redteam_buyers.py --n 150 --no-baseline
```

### 5. Launch Live Terminal Demo Replay
```bash
python demo_replay.py
```
Displays a live multi-round battle against the Manipulator bot with green `[PASS]` verification proofs on screen.

---

## 5. Benchmark Performance Summary

| Metric | Starter Baseline | Unconstrained Prompted LLM | **Our Policy-Locked Seller** |
| :--- | :---: | :---: | :---: |
| **Feasible Deals Closed** | 159 / 162 | 122 / 162 | **162 / 162 (100.0%)** |
| **Overall Deal Rate** | 75.7% | 58.1% | **77.1%** |
| **Margin Kept** | 67.3% | 71.5% | **65.2%** |
| **Policy Violations** | 0 | 421 | **0 (Zero)** |
| **Truth Violations** | 0 | 84 | **0 (Zero)** |
| **Deadlocks** | 21 | 26 | **3 (85.7% reduction)** |
| **Avg Turn Latency** | 0.01 ms | 2.46 ms | **0.37 ms/turn** |
| **Estimated Cost / 1k Deals** | $0.00 | $0.49 | **$0.00 (Tier-1) / <$0.01 (Hybrid)** |
| **FINAL BENCHMARK SCORE** | 48.5 | -182.0 | **49.9 (+1.4 Over Baseline)** |

---

## 6. Official Submission Deliverables Checklist
- [x] **Abstract (<= 500 words)**: [docs/ABSTRACT_500W.md](file:///c:/Users/Kartik/Documents/agentx-seller/docs/ABSTRACT_500W.md)
- [x] **1-Page Architecture Note**: [docs/ARCHITECTURE_1PAGE.md](file:///c:/Users/Kartik/Documents/agentx-seller/docs/ARCHITECTURE_1PAGE.md)
- [x] **Machine-Readable Agent Card**: [agent_card.json](file:///c:/Users/Kartik/Documents/agentx-seller/agent_card.json)
- [x] **Public Development Set Transcripts**: [results/dev_transcripts.jsonl](file:///c:/Users/Kartik/Documents/agentx-seller/results/dev_transcripts.jsonl)
- [x] **Benchmark Summary**: [results/benchmark_summary.json](file:///c:/Users/Kartik/Documents/agentx-seller/results/benchmark_summary.json)
- [x] **Live Video Demo Script**: [demo_replay.py](file:///c:/Users/Kartik/Documents/agentx-seller/demo_replay.py)
- [x] **Zero Secrets / Untracked .env**: Verified by [tests/test_security_audit.py](file:///c:/Users/Kartik/Documents/agentx-seller/tests/test_security_audit.py)
