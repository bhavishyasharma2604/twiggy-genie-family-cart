# Engineering Decisions Log

1. **Shared Domain + Guardrails Layer (`app/commerce.py`, `app/guardrails.py`):** Both REST routes and all 8 MCP tools call the exact same functions so safety rules (diet, allergens, IST open hours, single-use `confirmation_id`) cannot drift between the web app and external MCP clients.
2. **Pure ASGI `/mcp` Middleware (`MCPGatewayMiddleware`):** Mounting a Starlette sub-app at `/mcp` triggers `307 Temporary Redirect` to `/mcp/`. Intercepting `/mcp` and `/mcp/` in a pure ASGI middleware eliminates redirects, preserves SSE/streaming, and enforces `Origin` (`403`) and Bearer (`401`) before MCP JSON-RPC parsing.
3. **SQLite WAL + Auto-Seed on Startup (`app/seed.py`):** Zero-infra deployment on Render/Railway free tier; auto-downloads and SHA-256 verifies `1797832421911-twiggy_genie_v1.zip` if local dataset files are absent.
4. **Timestamp-Driven Order Lifecycle:** `placed_at` in SQLite drives deterministic transitions (`0s PLACED`, `15s ACCEPTED`, `35s PREPARING`, `60s OUT_FOR_DELIVERY`, `90s DELIVERED`), surviving server restarts cleanly.
5. **Phase 2 Bonus Choice — Genie Family Cart (`app/family_cart.py`):** Extends the guardrail engine to multi-member households (`jain` + `no-peanut` + `mild-spice` + `sub_budget`) with deterministic remainder-paise ledger splitting and versioned member approvals.
