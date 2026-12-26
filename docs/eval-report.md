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
| Average Latency (ms) | 33.54 |
| Total Wall Time (s) | 8.02 |

## Per-Intent Results

| ID | City | Literal | Adjusted | Tools | Latency (ms) | Notes / Gap |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Bengaluru | PASS | PASS | 4 | 32.7 | OK |
| 2 | Mumbai | PASS | PASS | 4 | 31.1 | OK |
| 3 | Chennai | PASS | PASS | 1 | 54.7 | OK |
| 4 | Delhi | PASS | PASS | 0 | 4.0 | OK |
| 5 | Pune | FAIL | PASS | 1 | 45.1 | Dataset has 0 biryani dishes in Pune |
| 6 | Bengaluru | PASS | PASS | 1 | 13.4 | OK |
| 7 | Bengaluru | PASS | PASS | 4 | 36.8 | OK |
| 8 | Mumbai | PASS | PASS | 4 | 22.6 | OK |
| 9 | Delhi | PASS | PASS | 4 | 39.0 | OK |
| 10 | Hyderabad | PASS | PASS | 1 | 24.0 | OK |
| 11 | Pune | PASS | PASS | 1 | 5.5 | OK |
| 12 | Chennai | PASS | PASS | 1 | 47.9 | OK |
| 13 | Bengaluru | PASS | PASS | 4 | 35.9 | OK |
| 14 | Mumbai | PASS | PASS | 4 | 33.4 | OK |
| 15 | Delhi | FAIL | PASS | 1 | 53.5 | Dataset has 0 biryani dishes in Delhi |
| 16 | Hyderabad | PASS | PASS | 4 | 28.1 | OK |
| 17 | Pune | PASS | PASS | 1 | 45.8 | OK |
| 18 | Chennai | PASS | PASS | 1 | 12.7 | OK |
| 19 | Bengaluru | PASS | PASS | 1 | 56.0 | OK |
| 20 | Mumbai | FAIL | PASS | 1 | 46.3 | No safe dish in Mumbai fits total <= ₹150 incl. GST+delivery |
| 21 | Delhi | PASS | PASS | 4 | 37.5 | OK |
| 22 | Hyderabad | PASS | PASS | 4 | 31.8 | OK |
| 23 | Pune | PASS | PASS | 4 | 36.9 | OK |
| 24 | Chennai | PASS | PASS | 1 | 26.1 | OK |
| 25 | Bengaluru | PASS | PASS | 1 | 4.8 | OK |
| 26 | Mumbai | PASS | PASS | 1 | 46.9 | OK |
| 27 | Delhi | PASS | PASS | 4 | 36.6 | OK |
| 28 | Hyderabad | PASS | PASS | 4 | 30.4 | OK |
| 29 | Pune | FAIL | PASS | 1 | 52.2 | Dataset has 0 biryani dishes in Pune |
| 30 | Chennai | PASS | PASS | 4 | 37.4 | OK |
| 31 | Bengaluru | PASS | PASS | 1 | 34.4 | OK |
| 32 | Mumbai | PASS | PASS | 1 | 7.0 | OK |
| 33 | Delhi | PASS | PASS | 1 | 65.0 | OK |
| 34 | Hyderabad | FAIL | PASS | 1 | 47.7 | No safe dish in Hyderabad fits total <= ₹150 incl. GST+delivery |
| 35 | Pune | PASS | PASS | 4 | 41.0 | OK |
| 36 | Chennai | PASS | PASS | 4 | 28.5 | OK |
| 37 | Bengaluru | PASS | PASS | 4 | 30.5 | OK |
| 38 | Mumbai | PASS | PASS | 1 | 23.7 | OK |
| 39 | Delhi | PASS | PASS | 1 | 5.6 | OK |
| 40 | Hyderabad | PASS | PASS | 1 | 49.2 | OK |
