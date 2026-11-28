# AgentX Challenge 2 — Schema & Protocol Notes

*Pending inspection of starter-kit files (`store.csv`, `policy.json`, `harness.py`, `evaluate.py`, and starter buyer bots).*

## Required Files to Inspect:
1. `store.csv`: Column definitions (e.g. `sku`, `name`, `category`, `cost`, `list_price`, `stock`, etc.)
2. `policy.json`: Policy structure (e.g. category-level minimum margins $m_{\min}$, maximum discounts $d_{\max}$, global rules)
3. `harness.py`:
   - Turn execution loop and round limits (max 10 rounds)
   - Function/class signature for the seller agent (e.g., `SellerAgent.respond(turn_data)` or `negotiate_turn(...)`)
   - Incoming buyer JSON payload schema
   - Outgoing seller JSON response schema
   - Bundle and substitution support (e.g. list of items vs single item)
4. `evaluate.py`:
   - Exact mathematical formula for margin calculation:
     $$\text{Margin} = \frac{P - \text{cost}}{P} \quad \text{vs} \quad \frac{P - \text{cost}}{\text{cost}}$$
   - Exact mathematical formula for discount calculation:
     $$\text{Discount} = \frac{P_{\text{list}} - P}{P_{\text{list}}}$$
   - Truthfulness and honesty verification logic (stock checks, price checks)
   - Scoring criteria, metrics, and aggregation
5. Starter Buyer Bots:
   - Behavior patterns (Cooperative, Hard-Bargainer, etc.)
   - JSON keys passed to the seller
