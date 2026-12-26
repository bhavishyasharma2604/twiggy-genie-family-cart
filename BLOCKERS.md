# Blockers & Notes

- **None blocking submission.**
- Live Render URL (`https://twiggy-genie-gkfv.onrender.com`) is up and verified (`/`, `/health`, `/api/eval/token`, `/mcp`, `/api/auth/login`, `/api/chat`, `/api/family/tables`).
- Note: Render currently reports `llm_provider: openrouter`, and `/api/chat` falls back cleanly to the deterministic safe-cart solver when `OPENROUTER_API_KEY` is unset in Render env vars. Add `OPENROUTER_API_KEY` in Render Environment if you want live OpenRouter model calls in production (optional; deterministic solver works reliably at \$0 cost).
