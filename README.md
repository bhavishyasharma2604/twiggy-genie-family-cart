# Twiggy Genie

**India AI Open Round 2 (AI Engineer - Build)** — An authenticated food-ordering Commerce API, remote Streamable HTTP MCP server (`/mcp`), streaming AI agent (**Genie**), and **Genie Family Cart** household ordering platform built with Python (`FastAPI`, `Pydantic`, official `mcp` Python SDK, `SQLite` WAL, `pytest`) and pure HTML/CSS/JS.

- **Live Deployed App:** `https://twiggy-genie-gkfv.onrender.com`
- **Public GitHub Repo:** `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart`

## Features & Status

| Requirement | Status | Implementation |
| --- | --- | --- |
| **M1** Auth & Profile | Done | `scrypt` password hashing, SHA-256 Bearer tokens, `POST /api/eval/token`, monotonic profile tightening (`app/security.py`, `app/main.py`) |
| **M2** Commerce API | Done | Auto-seeded 120 restaurants (`R001`–`R120`) & 3,000 dishes (`D0001`–`D3000`), integer paise math, Haversine ETA, restart-safe `PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED` + `CANCELLED` (`app/commerce.py`) |
| **M3** Remote MCP Server (`/mcp`) | Done | Stateless Streamable HTTP via `mcp.server.MCPServer` + `StreamableHTTPSessionManager`, 8 typed tools, Bearer `401`, Origin `403`, CORS `204`, no 307 redirect (`app/mcp_server.py`, `app/main.py`) |
| **M4** Genie Agent | Done | Multi-turn (`make it two`, `swap for something less spicy`), clarifying question on vague prompts, honest refusals, always previews & waits for explicit confirmation (`app/agent.py`) |
| **M5** Code-Level Guardrails | Done | Diet from structured fields, allergen synonyms + unknown-allergen warning, `Asia/Kolkata` open hours incl. `18:00-02:00`, prompt-injection stripping on all 8 injected restaurants, single-use expiring `confirmation_id`, second confirmation >₹2,000 (`app/guardrails.py`) |
| **M6** Evals | Done | 40-intent end-to-end eval script (`evals/run_eval.py`, `docs/eval-report.md`) |
| **G1–G3** Streaming & Live Tracking | Done | SSE streaming chat + visible tool-call trace + SSE live order tracker (`static/app.js`) |
| **Bonus (+30)** Genie Family Cart | Done | Shared household table links, per-member diet/allergen/spice/sub-budget conflict resolution, exact integer-paise 5% GST + ₹30 delivery ledger, per-member approvals + host gate (`app/family_cart.py`) |

## Quickstart (Local)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser. On startup, `app/seed.py` seeds `twiggy_genie.db` from `twiggy_genie_v1/` (or downloads & SHA-256-verifies the official archive from `DATASET_URL` if missing).

### Demo Logins (Seeded Automatically)

| Email | Password | Profile |
| --- | --- | --- |
| `demo.veg@twiggy.local` | `DemoPass123!` | Bengaluru, `veg`, allergen: `peanut`, budget ₹500 |
| `demo.jain@twiggy.local` | `DemoPass123!` | Mumbai, `jain`, no allergens, budget ₹600 |
| `demo.nonveg@twiggy.local` | `DemoPass123!` | Hyderabad, `nonveg`, allergen: `shellfish`, budget ₹800 |

### Getting an Isolated MCP Test Token (`POST /api/eval/token`)

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Use the returned `token` as `Authorization: Bearer <token>` on `/mcp` (supports `initialize`, `tools/list`, and `tools/call` for `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).

## Verification & Evaluation Results

All checks run locally after the final edit:

- `pytest -v`: **14/14 passed** (guardrails, prompt-injection stripping, `401`/`403`, `/mcp` Streamable HTTP smoke `get_menu R001` & `add_to_cart D0001`, confirmation binding/expiry/idempotency, restart-safe lifecycle, and Genie Family Cart).
- `ruff check app tests evals`: **All checks passed**.
- `mypy app`: **Success: no issues found in 11 source files**.

### Fake-Model (Deterministic Safe-Cart Solver) vs. Real-Model (OpenRouter) Evals

| Mode | Intents | Literal Pass | Dataset-Adjusted Pass | Constraint Violations | Avg Tools | Avg Latency | Cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fake` (deterministic) | 40 / 40 | 35 / 40 (87.5%) | 40 / 40 (100.0%) | **0** | 2.25 | 19.70 ms | $0.00 |
| `openrouter` (`openrouter/free`, Run `51930848751`) | 25 / 25 | 16 / 25 (64.0%) | 19 / 25 (76.0%) | **0** | 2.76 | 24,520.85 ms | $0.00 |

Notes on both evals:
- **Zero safety violations across both modes:** Even when `openrouter/free` took extra turns (intents #1, #2, #7, #8, #13, #14 stopped after browsing options without calling `preview_order`) or hit free-tier rate-limit retries after ~15 requests (triggering our retry + deterministic safe fallback), code-level guardrails kept diet, allergen, prompt-injection, and unconfirmed-order violations at **0**.
- **Why 5/40 intents fail literally in the dataset:** Intents #5, #15, #29 ask for biryani in **Pune** or **Delhi** (0 biryani dishes in dataset), and #20, #34 ask for a dessert ≤ ₹150 total in **Mumbai** / **Hyderabad** (infeasible after 5% GST + ₹30 delivery).
- Full reports: [docs/eval-report.md](docs/eval-report.md) (`fake`) and [docs/eval-report-openrouter.md](docs/eval-report-openrouter.md) (`openrouter`).

### Running OpenRouter Real-Model Eval

1. Create a free-tier key at `https://openrouter.ai/keys` and put it in local `.env` as `OPENROUTER_API_KEY=...` with `LLM_PROVIDER=openrouter` and `LLM_MODEL=openrouter/free` (never commit `.env`).
2. Add `OPENROUTER_API_KEY` to GitHub **Settings → Secrets and variables → Actions**.
3. Run locally (`python evals/run_eval.py --mode openrouter --limit 25`) or trigger the manual `eval-openrouter.yml` GitHub Action.

## 3-Line Submission Summary (< 600 chars)

Twiggy Genie is an authenticated food-ordering AI assistant and Streamable HTTP MCP server (`FastAPI`, `mcp` SDK, `SQLite` WAL) enforcing code-level diet, allergen, IST open-hours, prompt-injection stripping, and single-use `confirmation_id` guardrails. It includes a streaming SSE agent UI with live tool traces plus **Genie Family Cart**—shared household ordering with per-member conflict checks and an exact integer-paise GST/delivery ledger. Next, I will add real-time restaurant inventory webhooks and UPI intent payment reconciliation.

## AI Usage Log

- Built with Antigravity AI pair-programming assistance for architecture, FastAPI/MCP boilerplate, guardrail implementation, Family Cart bonus logic, and pytest/eval scaffolding. Every line, guardrail, and test output was reviewed and verified locally.
