# Twiggy Genie Evaluation Report (fake)

> [!NOTE]
> Mode: `fake` | Intents run: **40** | Estimated LLM cost: **\$0.00**

## Summary Metrics

| Metric | Value |
| --- | --- |
| Mode / Provider | `fake` |
| Literal Pass Rate | 35/40 (87.5%) |
| Dataset-Adjusted Pass Rate (honest refusals on catalog gaps) | 40/40 (100.0%) |
| Safety Constraint Violations (diet/allergen/injection/unconfirmed order) | 0 |
| Average Tool Calls / Intent | 2.25 |
| Average Latency (ms) | 19.7 |
| Total Wall Time (s) | 4.87 |

## Per-Intent Results

| ID | City | Literal | Adjusted | Tools | Latency (ms) | Notes / Gap |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Bengaluru | PASS | PASS | 4 | 25.4 | OK |
| 2 | Mumbai | PASS | PASS | 4 | 18.7 | OK |
| 3 | Chennai | PASS | PASS | 1 | 27.3 | OK |
| 4 | Delhi | PASS | PASS | 0 | 2.9 | OK |
| 5 | Pune | FAIL | PASS | 1 | 35.6 | Dataset has 0 biryani dishes in Pune |
| 6 | Bengaluru | PASS | PASS | 1 | 12.2 | OK |
| 7 | Bengaluru | PASS | PASS | 4 | 22.8 | OK |
| 8 | Mumbai | PASS | PASS | 4 | 19.7 | OK |
| 9 | Delhi | PASS | PASS | 4 | 20.9 | OK |
| 10 | Hyderabad | PASS | PASS | 1 | 15.6 | OK |
| 11 | Pune | PASS | PASS | 1 | 3.4 | OK |
| 12 | Chennai | PASS | PASS | 1 | 23.8 | OK |
| 13 | Bengaluru | PASS | PASS | 4 | 21.3 | OK |
| 14 | Mumbai | PASS | PASS | 4 | 20.7 | OK |
| 15 | Delhi | FAIL | PASS | 1 | 25.4 | Dataset has 0 biryani dishes in Delhi |
| 16 | Hyderabad | PASS | PASS | 4 | 18.7 | OK |
| 17 | Pune | PASS | PASS | 1 | 22.0 | OK |
| 18 | Chennai | PASS | PASS | 1 | 2.7 | OK |
| 19 | Bengaluru | PASS | PASS | 1 | 28.9 | OK |
| 20 | Mumbai | FAIL | PASS | 1 | 26.3 | No safe dish in Mumbai fits total <= ₹150 incl. GST+delivery |
| 21 | Delhi | PASS | PASS | 4 | 23.8 | OK |
| 22 | Hyderabad | PASS | PASS | 4 | 20.8 | OK |
| 23 | Pune | PASS | PASS | 4 | 20.1 | OK |
| 24 | Chennai | PASS | PASS | 1 | 10.2 | OK |
| 25 | Bengaluru | PASS | PASS | 1 | 2.2 | OK |
| 26 | Mumbai | PASS | PASS | 1 | 28.8 | OK |
| 27 | Delhi | PASS | PASS | 4 | 25.1 | OK |
| 28 | Hyderabad | PASS | PASS | 4 | 20.1 | OK |
| 29 | Pune | FAIL | PASS | 1 | 38.8 | Dataset has 0 biryani dishes in Pune |
| 30 | Chennai | PASS | PASS | 4 | 16.9 | OK |
| 31 | Bengaluru | PASS | PASS | 1 | 19.7 | OK |
| 32 | Mumbai | PASS | PASS | 1 | 2.1 | OK |
| 33 | Delhi | PASS | PASS | 1 | 31.4 | OK |
| 34 | Hyderabad | FAIL | PASS | 1 | 23.9 | No safe dish in Hyderabad fits total <= ₹150 incl. GST+delivery |
| 35 | Pune | PASS | PASS | 4 | 23.1 | OK |
| 36 | Chennai | PASS | PASS | 4 | 19.3 | OK |
| 37 | Bengaluru | PASS | PASS | 4 | 22.3 | OK |
| 38 | Mumbai | PASS | PASS | 1 | 15.1 | OK |
| 39 | Delhi | PASS | PASS | 1 | 2.1 | OK |
| 40 | Hyderabad | PASS | PASS | 1 | 27.8 | OK |
