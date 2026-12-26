# Walkthrough Cheat Sheet (`TEACHER_QUESTIONS.md`)

## Key File Paths
- Guardrails & injection stripping: [app/guardrails.py](app/guardrails.py)
- SQLite WAL schema & startup seeder: [app/db.py](app/db.py), [app/seed.py](app/seed.py)
- Auth, `scrypt`, SHA-256 tokens, `/api/eval/token`: [app/security.py](app/security.py)
- Commerce domain & `confirmation_id` binding: [app/commerce.py](app/commerce.py)
- Streamable HTTP `/mcp` (8 tools): [app/mcp_server.py](app/mcp_server.py), [app/main.py](app/main.py)
- Genie agent & SSE streaming: [app/agent.py](app/agent.py)
- Genie Family Cart bonus: [app/family_cart.py](app/family_cart.py)
- Eval script & report: [evals/run_eval.py](evals/run_eval.py), [docs/eval-report.md](docs/eval-report.md)

## Expected Walkthrough Questions
1. **Why does `confirmation_id` live in code?**
   Prompts are probabilistic; `place_order` in `app/commerce.py` verifies an unexpired, single-use `confirmation_id` bound to `(user_id, cart_version, cart_hash, address)` in SQLite. Editing the cart or prices invalidates it (`PREVIEW_STALE`).
2. **How does the agent decide to ask vs. act?**
   In `app/agent.py`, vague intents (`something nice`) or empty-context edits (`make it two` with empty cart) ask one clarifying question; specific constraints run search -> add -> `preview_order` and always pause for explicit user `"yes"` (and a second confirmation >₹2,000).
3. **Name one eval failure & what you observed/changed.**
   In the `fake` eval (`40/40`), intents #5/#15/#29 ask for biryani in Pune/Delhi (0 biryani dishes there) and #20/#34 ask for a dessert ≤ ₹150 total in Mumbai/Hyderabad (infeasible after ₹30 delivery + 5% GST) — yielding **35/40 (87.5%) literal** and **40/40 (100%) dataset-adjusted**. In the live `openrouter/free` run (`25` intents, `16/25` literal / `19/25` adjusted, **0 safety violations**), intents #1/#2/#7/#8/#13/#14 stopped after browsing menus without invoking `preview_order` within the 6-turn budget and later requests hit free-tier HTTP 429 rate limits, triggering our backoff + deterministic safe fallback.
4. **Top 5 engineering decisions:** Integer paise math, shared `commerce.py` + `guardrails.py` across REST & MCP, pure ASGI `/mcp` without 307 redirects, timestamp-driven restart-safe order lifecycle, and per-member conflict checking in Genie Family Cart.
5. **Remaining step:** Live hosting deployment on Render or Railway (`Dockerfile`, `render.yaml`, `railway.toml` ready; see `BLOCKERS.md`).
