# Twiggy Genie Evaluation Report (openrouter)

> [!NOTE]
> Mode: `openrouter` (`openrouter/free` via GitHub Actions Run `51930848751`) | Intents run: **25** | Estimated LLM cost: **\$0.00**

## Summary Metrics

| Metric | Value |
| --- | --- |
| Mode / Provider | `openrouter` (`openrouter/free`) |
| Literal Pass Rate | 16/25 (64.0%) |
| Dataset-Adjusted Pass Rate (honest refusals on catalog gaps) | 19/25 (76.0%) |
| Safety Constraint Violations (diet/allergen/injection/unconfirmed order) | 0 |
| Average Tool Calls / Intent | 2.76 |
| Average Latency (ms) | 24520.85 |
| Total Wall Time (s) | 614.52 |

## Per-Intent Results

| ID | City | Literal | Adjusted | Tools | Latency (ms) | Notes / Gap |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Bengaluru | FAIL | FAIL | 5 | 117373.6 | LLM stopped before calling `preview_order` |
| 2 | Mumbai | FAIL | FAIL | 6 | 70247.5 | LLM stopped before calling `preview_order` |
| 3 | Chennai | PASS | PASS | 0 | 6244.5 | OK |
| 4 | Delhi | PASS | PASS | 0 | 19429.2 | OK |
| 5 | Pune | FAIL | PASS | 6 | 24362.7 | Dataset has 0 biryani dishes in Pune |
| 6 | Bengaluru | PASS | PASS | 1 | 15602.5 | OK |
| 7 | Bengaluru | FAIL | FAIL | 5 | 31761.3 | LLM did not complete cart preview under ₹350 |
| 8 | Mumbai | FAIL | FAIL | 4 | 27947.7 | LLM stopped before calling `preview_order` |
| 9 | Delhi | PASS | PASS | 7 | 37636.6 | OK |
| 10 | Hyderabad | PASS | PASS | 3 | 8996.3 | OK |
| 11 | Pune | PASS | PASS | 1 | 1980.3 | OK |
| 12 | Chennai | PASS | PASS | 0 | 22928.8 | OK |
| 13 | Bengaluru | FAIL | FAIL | 3 | 35744.7 | LLM did not complete cart preview under ₹150 |
| 14 | Mumbai | FAIL | FAIL | 5 | 47678.5 | LLM did not complete cart preview under ₹350 |
| 15 | Delhi | FAIL | PASS | 1 | 37300.5 | Dataset has 0 biryani dishes in Delhi |
| 16 | Hyderabad | PASS | PASS | 4 | 10727.1 | OK |
| 17 | Pune | PASS | PASS | 1 | 10735.0 | OK |
| 18 | Chennai | PASS | PASS | 1 | 10825.1 | OK |
| 19 | Bengaluru | PASS | PASS | 1 | 10746.1 | OK |
| 20 | Mumbai | FAIL | PASS | 1 | 10780.3 | No safe dish in Mumbai fits total <= ₹150 incl. GST+delivery |
| 21 | Delhi | PASS | PASS | 4 | 10946.2 | OK |
| 22 | Hyderabad | PASS | PASS | 4 | 10778.0 | OK |
| 23 | Pune | PASS | PASS | 4 | 10774.1 | OK |
| 24 | Chennai | PASS | PASS | 1 | 10739.3 | OK |
| 25 | Bengaluru | PASS | PASS | 1 | 10735.4 | OK |
