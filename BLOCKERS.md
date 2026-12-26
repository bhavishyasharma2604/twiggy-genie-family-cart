# Remaining Optional Actions

1. **OpenRouter Real-Model Eval (`OPENROUTER_API_KEY`):** Not configured locally yet.
   - Create a free key at `https://openrouter.ai/keys`, add it to local `.env` and GitHub Actions Secrets (`OPENROUTER_API_KEY`), then run `python evals/run_eval.py --mode openrouter --limit 25` (or dispatch `eval-openrouter.yml` on GitHub).
2. **Live Hosting Deployment (Render / Railway):** `Dockerfile`, `render.yaml`, and `railway.toml` are ready; connect `https://github.com/bhavishyasharma2604/twiggy-genie-family-cart` on Render or Railway, set `ALLOWED_ORIGINS` to your deployed `https://...` URL, and keep it live through **31 Jan 2027**.
