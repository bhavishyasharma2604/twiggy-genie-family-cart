# GitHub Changes Log

Repository: `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart` (Public)
Owner: `bhavishyasharma2604`
Created At: `2026-12-26T09:04:24Z` (`2026-12-26 14:34:24 IST`)
Local Workspace: `C:\Users\lenovo\OneDrive\Documents\Twiggy`

## Action History

1. **Create Public Repository**
   - Command: `gh repo create bhavishyasharma2604/twiggy-genie-family-cart --public`
   - Result: Created `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart` (`private: false`, `default_branch: main`).

2. **Commit 1 — Bootstrap `.gitignore`**
   - SHA: `7fbab1c788afe3c24acd173ccb9f7b5493a0ef44`
   - Branch: `main`
   - Files (`1`): `.gitignore` (excludes `.env`, `*.db*`, `*.zip`, `twiggy_genie_v1/`, `.venv/`, `logs/*`, `evals/results/*`).

3. **Commit 2 — Dependencies & Environment Template**
   - SHA: `a781d09e58361cfb22cc5872d682f0aa06052a1e`
   - Branch: `main`
   - Files (`5`): `.env.example`, `requirements.txt`, `pyproject.toml`, `logs/.gitkeep`, `evals/results/.gitkeep`.

4. **Commit 3 — Phase 1 Core Backend, Guardrails, MCP & Genie Agent**
   - SHA: `d9be0b9cac4ecd2f9f956fff4b3512eed9f488b4`
   - Branch: `main`
   - Files (`10`): `app/__init__.py`, `app/config.py`, `app/db.py`, `app/guardrails.py`, `app/security.py`, `app/seed.py`, `app/commerce.py`, `app/mcp_server.py`, `app/agent.py`, `app/main.py`.

5. **Commit 4 — Phase 2 Genie Family Cart Bonus, Streaming UI, Tests, Eval & Docs**
   - SHA: `c64328cc31eedceb797ad457507aa141b76c12ce`
   - Branch: `main`
   - Files (`25`): `app/family_cart.py`, `static/index.html`, `static/styles.css`, `static/app.js`, `tests/conftest.py`, `tests/test_guardrails.py`, `tests/test_api_and_mcp.py`, `tests/test_family_cart.py`, `evals/__init__.py`, `evals/run_eval.py`, `docs/eval-report.md`, `.github/workflows/ci.yml`, `.github/workflows/eval-fake.yml`, `.github/workflows/eval-openrouter.yml`, `Dockerfile`, `render.yaml`, `railway.toml`, `README.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `REVIEW.md`, `TEACHER_QUESTIONS.md`, `PHASE2_TESTING.md`, `PROGRESS.md`, `BLOCKERS.md`.

6. **Branch Creation — `phase-2`**
   - Initialized `refs/heads/phase-2` from `main`.

7. **Commit 5 — CI Runner Fixes & GitHub Changes Log**
   - SHA: `c4c1721a75e95f822c2757ec6a1ab37bb472add6`
   - Branch: `main` (and fast-forwarded `refs/heads/phase-2` to `c4c1721a75e95f822c2757ec6a1ab37bb472add6`)
   - Files (`5`): `pyproject.toml`, `evals/run_eval.py`, `.github/workflows/ci.yml`, `docs/eval-report.md`, `GITHUB_CHANGES_LOG.md`.

8. **GitHub Actions Verification (Commit `c4c1721a75e95f822c2757ec6a1ab37bb472add6`)**
   - `CI` (`main`, Run `51926428999`): **success** — `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart/actions/runs/51926428999`
   - `CI` (`phase-2`, Run `51926432232`): **success** — `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart/actions/runs/51926432232`
   - `Eval (Fake Deterministic Model)` (`main`, Run `51926428968`): **success** — `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart/actions/runs/51926428968`

9. **OpenRouter Real-Model Eval Dispatch (`eval-openrouter.yml`)**
   - Run `51930848751` (`2026-12-26T09:52:41Z`): **success** — `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart/actions/runs/51930848751`
   - Result (`25` intents on `openrouter/free`): `16/25` (64.0%) literal, `19/25` (76.0%) adjusted, **0 safety constraint violations**, avg `2.76` tool calls, `$0.00` cost.

10. **Commit 6 — Save OpenRouter Eval Report & Update Docs**
   - SHA: `b904cc0c5e26e7264a1be15c263a019ccadfcf6d`
   - Branch: `main` (and fast-forwarded `refs/heads/phase-2` to `b904cc0c5e26e7264a1be15c263a019ccadfcf6d`)
   - Files (`6`): `docs/eval-report-openrouter.md`, `README.md`, `TEACHER_QUESTIONS.md`, `PROGRESS.md`, `BLOCKERS.md`, `GITHUB_CHANGES_LOG.md`.
   - `CI` (`main`, Run `51934094104`): **success** — `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart/actions/runs/51934094104`
   - `CI` (`phase-2`, Run `51934094704`): **success** — `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart/actions/runs/51934094704`
   - `Eval (Fake Deterministic Model)` (`main`, Run `51934094177`): **success** — `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart/actions/runs/51934094177`

11. **Commit 7 — Document Verified Live Render URL (`https://twiggy-genie-gkfv.onrender.com`)**
   - SHA: `cbec3ca41b43084ce559945e44c4dd4d7b476a94`
   - Branch: `main` (and fast-forwarded `refs/heads/phase-2` to `cbec3ca41b43084ce559945e44c4dd4d7b476a94`)
   - Updated `render.yaml`, `README.md`, `PROGRESS.md`, `BLOCKERS.md`, and `GITHUB_CHANGES_LOG.md` with the verified live Render URL.

12. **Commit 8 — Visually Styled `README.md` & CSS-Styled `static/banner.svg`**
   - Added CSS-styled SVG hero banner `static/banner.svg` and upgraded `README.md` with centered hero badges, two-column HTML feature cards, collapsible `<details>` sections, and Mermaid diagram.
