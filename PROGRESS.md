# Progress Log

- [x] Inspected dataset (`twiggy_genie_v1`: 120 restaurants, 3,000 dishes, 40 intents) & verified archive SHA-256
- [x] Created `.gitignore`, `.env.example`, pinned `requirements.txt`, `pyproject.toml`, `.gitkeep` files
- [x] Created `.venv` and installed Python dependencies (`fastapi`, `uvicorn`, `pydantic`, `mcp`, `httpx`, `python-dotenv`, `pytest`, `ruff`, `mypy`)
- [x] Built `app/config.py`, `app/db.py`, `app/seed.py`, `app/security.py`, `app/guardrails.py`
- [x] Built `app/commerce.py`, `app/mcp_server.py`, `app/agent.py`, `app/family_cart.py`, `app/main.py`
- [x] Built pure HTML/CSS/JS streaming Web UI + Genie Family Cart UI in `static/`
- [x] Added 14 pytest tests covering guardrails, prompt injections, `/mcp`, confirmation binding, lifecycle, and Family Cart
- [x] Added 40-intent eval runner (`evals/run_eval.py`) and generated `docs/eval-report.md`
- [x] Wrote `README.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `REVIEW.md`, `TEACHER_QUESTIONS.md`, `PHASE2_TESTING.md`, `BLOCKERS.md`
- [x] Added least-privilege `.github/workflows/` (`ci.yml`, `eval-fake.yml`, `eval-openrouter.yml`) and `Dockerfile`, `render.yaml`, `railway.toml`
- [x] Created public GitHub repo `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart` and pushed verified codebase
- [x] Configured `OPENROUTER_API_KEY` in GitHub Secrets and ran `eval-openrouter.yml` (`16/25` literal, `19/25` adjusted, `0` safety violations)
- [x] Deployed live to Render (`https://twiggy-genie-gkfv.onrender.com`) and verified `/`, `/health`, `/api/eval/token`, `/mcp`, chat, and Family Cart
