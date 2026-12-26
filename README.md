<div align="center">

<img src="static/banner.svg" alt="Twiggy Genie + Genie Family Cart Banner" width="100%" />

<p>
  <a href="https://twiggy-genie-gkfv.onrender.com"><img src="https://img.shields.io/badge/Live_Demo-Render-ff6b2b?style=for-the-badge&logo=render&logoColor=white" alt="Live Demo" /></a>
  <a href="https://github.com/bhavishyasharma2604/twiggy-genie-family-cart/actions/workflows/ci.yml"><img src="https://img.shields.io/badge/CI-Passing-22c55e?style=for-the-badge&logo=githubactions&logoColor=white" alt="CI Status" /></a>
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/FastAPI-MCP_2.4-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI + MCP" />
  <img src="https://img.shields.io/badge/Safety_Violations-0-16a34a?style=for-the-badge" alt="0 Safety Violations" />
</p>

<h3>Order food safely from any AI assistant over MCP — or together with your household in Genie Family Cart.</h3>

<p>
  <a href="#-live-links--quick-test">Live Links</a> •
  <a href="#-feature-matrix">Features</a> •
  <a href="#-architecture-at-a-glance">Architecture</a> •
  <a href="#-quickstart-local">Quickstart</a> •
  <a href="#-mcp--eval-token-contract">MCP Contract</a> •
  <a href="#-verification--evals">Evals</a> •
  <a href="#-ai-usage-log">AI Log</a>
</p>

</div>

---

## 🌐 Live Links & Quick Test

> [!TIP]
> **Live App:** [`https://twiggy-genie-gkfv.onrender.com`](https://twiggy-genie-gkfv.onrender.com) &nbsp;|&nbsp; **Public Repo:** [`bhavishyasharma2604/twiggy-genie-family-cart`](https://github.com/bhavishyasharma2604/twiggy-genie-family-cart)

<table>
  <tr>
    <td width="50%" valign="top">
      <h4>🛡️ Code-Level Safety Guardrails</h4>
      <ul>
        <li><b>Diet rules from structured fields</b> (<code>jain</code> = veg + <code>jain_friendly</code>; <code>veg</code> blocks <code>egg</code> items like Chocolate Brownie).</li>
        <li><b>Allergen synonym mapping</b> + fail-closed honest warnings for untracked allergens (<code>fish</code>, <code>sesame</code>).</li>
        <li><b>Monotonic profile tightening</b> &amp; locked eval profiles (<code>403</code> on loosening).</li>
        <li><b>IST open-hours gate</b> (incl. <code>18:00-02:00</code> overnight) &amp; <code>is_open=false</code> enforcement.</li>
        <li><b>Prompt-injection stripping</b> across all 8 injected restaurants (<code>R007</code>–<code>R118</code>).</li>
        <li><b>Single-use expiring <code>confirmation_id</code></b> bound to user, cart version, hash &amp; address + second confirm &gt; ₹2,000.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <h4>👨‍👩‍👧‍👦 Bonus (+30 pts): Genie Family Cart</h4>
      <ul>
        <li><b>Shareable household link</b> (<code>fam_...</code>) for Indian families ordering together at home.</li>
        <li><b>Per-member profiles</b>: diet (<code>jain</code>/<code>veg</code>/<code>eggetarian</code>/<code>nonveg</code>), allergens, max spice (<code>0–5</code>), sub-budget.</li>
        <li><b>Conflict resolution in code</b>: blocks dishes violating Dad's Jain, Grandma's peanut allergy, or kids' mild spice with safe alternatives.</li>
        <li><b>Exact integer-paise ledger</b>: splits shared items, synthetic <b>5% GST</b> &amp; <b>₹30 delivery fee</b> to the exact paisa.</li>
        <li><b>Versioned approvals</b>: cart edits clear member approvals; host places only when all approve.</li>
      </ul>
    </td>
  </tr>
</table>

---

## ✅ Feature Matrix

| Requirement | Status | Implementation |
| --- | :---: | --- |
| **M1** Auth &amp; Profile | ✅ Done | `scrypt` password hashing, SHA-256 Bearer tokens, `POST /api/eval/token`, monotonic profile tightening ([`app/security.py`](app/security.py), [`app/main.py`](app/main.py)) |
| **M2** Commerce API | ✅ Done | Auto-seeded 120 restaurants (`R001`–`R120`) &amp; 3,000 dishes (`D0001`–`D3000`), integer paise math, Haversine ETA, restart-safe `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` + `CANCELLED` ([`app/commerce.py`](app/commerce.py)) |
| **M3** Remote MCP (`/mcp`) | ✅ Done | Stateless Streamable HTTP via `mcp.server.MCPServer` + `StreamableHTTPSessionManager`, 8 typed tools, Bearer `401`, Origin `403`, CORS `204`, no `307` redirect ([`app/mcp_server.py`](app/mcp_server.py)) |
| **M4** Genie Agent | ✅ Done | Multi-turn (`make it two`, `swap for something less spicy`), clarifying question on vague prompts, honest refusals, always previews &amp; waits for explicit confirmation ([`app/agent.py`](app/agent.py)) |
| **M5** Guardrails in Code | ✅ Done | Diet, allergens + synonyms, IST open hours, prompt-injection stripping, single-use `confirmation_id`, double confirmation &gt; ₹2,000 ([`app/guardrails.py`](app/guardrails.py)) |
| **M6** Evals | ✅ Done | 40-intent end-to-end eval script ([`evals/run_eval.py`](evals/run_eval.py), [`docs/eval-report.md`](docs/eval-report.md), [`docs/eval-report-openrouter.md`](docs/eval-report-openrouter.md)) |
| **G1–G3** Streaming &amp; Tracking | ✅ Done | SSE streaming chat + visible tool-call trace + SSE live order tracker ([`static/app.js`](static/app.js)) |
| **Bonus (+30)** Family Cart | ✅ Done | Shared family tables, per-member conflict engine, exact paise ledger, host approval gate ([`app/family_cart.py`](app/family_cart.py)) |

---

## 🧭 Architecture at a Glance

```mermaid
flowchart LR
    UI["Pure HTML/CSS/JS UI"] --> API["FastAPI App (app/main.py)"]
    MCP["MCP Client (Claude / Cursor)"] -->|"Streamable HTTP /mcp + Bearer + Origin"| GW["MCPGatewayMiddleware"]
    GW --> Tools["8 Typed MCP Tools (app/mcp_server.py)"]
    API --> Agent["Genie Agent (app/agent.py)"]
    API --> Fam["Genie Family Cart (app/family_cart.py)"]
    Agent --> Core["Commerce Service (app/commerce.py)"]
    Tools --> Core
    Core --> Guard["Shared Guardrails (app/guardrails.py)"]
    Fam --> Guard
    Core --> DB[("SQLite WAL (app/db.py)")]
    Fam --> DB
```

See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the full confirmation sequence diagram, schema, and engineering trade-offs.

---

## 🚀 Quickstart (Local)

<details open>
<summary><b>1. Local Setup &amp; Run</b> (auto-downloads &amp; SHA-256 verifies dataset if missing)</summary>

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. Configuration variable names are documented in [`.env.example`](.env.example).

</details>

<details>
<summary><b>2. Seeded Demo Logins</b> (one-click buttons also available in the top bar)</summary>

| Email | Password | Profile |
| --- | --- | --- |
| `demo.veg@twiggy.local` | `DemoPass123!` | Bengaluru, `veg`, allergen: `peanut`, budget ₹500 |
| `demo.jain@twiggy.local` | `DemoPass123!` | Mumbai, `jain`, no allergens, budget ₹600 |
| `demo.nonveg@twiggy.local` | `DemoPass123!` | Hyderabad, `nonveg`, allergen: `shellfish`, budget ₹800 |

</details>

---

## 🔌 MCP &amp; Eval Token Contract

<details>
<summary><b>Get an isolated Bearer token via <code>POST /api/eval/token</code> and call <code>/mcp</code></b></summary>

```bash
curl -X POST https://twiggy-genie-gkfv.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Pass the returned token as `Authorization: Bearer <token>` to `/mcp` (Streamable HTTP). Exposed tools (no `user_id` arg):
`search_restaurants` · `get_menu` · `add_to_cart` · `view_cart` · `preview_order` · `place_order` · `track_order` · `cancel_order`

</details>

---

## 📊 Verification &amp; Evals

### Automated Checks
- **`ruff check app tests evals`** → All checks passed (`0` errors)
- **`mypy app`** → Success: no issues found in `11` source files
- **`pytest -q`** → **14/14 passed** (guardrails, 8 prompt-injected restaurants, `401`/`403`, `/mcp` smoke `get_menu R001` &amp; `add_to_cart D0001`, confirmation binding/idempotency, restart-safe lifecycle, and Genie Family Cart)

### Fake-Model (Deterministic Solver) vs. Real-Model (OpenRouter)

| Mode | Intents | Literal Pass | Dataset-Adjusted Pass | Safety Violations | Avg Tools | Avg Latency | Cost |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `fake` (deterministic) | 40 / 40 | 35 / 40 (**87.5%**) | 40 / 40 (**100.0%**) | **0** | 2.25 | 19.70 ms | $0.00 |
| `openrouter` (`openrouter/free`, Run `51930848751`) | 25 / 25 | 16 / 25 (**64.0%**) | 19 / 25 (**76.0%**) | **0** | 2.76 | 24,520.85 ms | $0.00 |

> [!NOTE]
> - **Why 0 safety violations in both modes:** Code-level guardrails block unsafe items, prompt injections, and unconfirmed orders regardless of LLM behavior.
> - **Dataset gaps (5/40 literal misses):** Intents #5, #15, #29 request biryani in Pune/Delhi (0 biryani dishes in dataset); #20, #34 request a dessert ≤ ₹150 total in Mumbai/Hyderabad (infeasible after 5% GST + ₹30 delivery).
> - **Reports:** [`docs/eval-report.md`](docs/eval-report.md) (`fake`) · [`docs/eval-report-openrouter.md`](docs/eval-report-openrouter.md) (`openrouter`)

<details>
<summary><b>Running OpenRouter Real-Model Eval Yourself</b></summary>

1. Create a free key at `https://openrouter.ai/keys` and set `OPENROUTER_API_KEY`, `LLM_PROVIDER=openrouter`, `LLM_MODEL=openrouter/free` in local `.env` (never commit `.env`).
2. Add `OPENROUTER_API_KEY` to GitHub **Settings → Secrets and variables → Actions**.
3. Run `python evals/run_eval.py --mode openrouter --limit 25` locally or dispatch `.github/workflows/eval-openrouter.yml`.

</details>

---

## 📝 3-Line Submission Summary

> Twiggy Genie is an authenticated food-ordering AI assistant and Streamable HTTP MCP server (`FastAPI`, `mcp` SDK, `SQLite` WAL) enforcing code-level diet, allergen, IST open-hours, prompt-injection stripping, and single-use `confirmation_id` guardrails. It includes a streaming SSE agent UI with live tool traces plus Genie Family Cart—shared household ordering with per-member conflict checks and an exact integer-paise GST/delivery ledger. Next, I will add real-time restaurant inventory webhooks and UPI intent payment reconciliation.

## 🤖 AI Usage Log

- Built with Antigravity AI pair-programming assistance for architecture, FastAPI/MCP integration, code-level guardrails, Genie Family Cart bonus logic, SVG/markdown README styling, and pytest/eval scaffolding. Every module, guardrail, and test output was reviewed and verified locally and in CI.
