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
   - Updated `pyproject.toml` (`pythonpath = ["."]`), `evals/run_eval.py` (`ensure_dataset(cfg)` so CI downloads & SHA-256-verifies dataset automatically), `.github/workflows/ci.yml` (scan `app tests evals static`), `docs/eval-report.md`, and added `GITHUB_CHANGES_LOG.md`.
   - Fast-forwarded `phase-2` to match `main` and verified GitHub Actions workflows (`CI` & `Eval (Fake Deterministic Model)`).
