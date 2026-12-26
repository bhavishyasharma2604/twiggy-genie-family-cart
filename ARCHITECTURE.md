# Architecture — Twiggy Genie & Genie Family Cart

## System Overview

```mermaid
flowchart LR
    UI["Pure HTML/CSS/JS Web UI (Chat SSE + Family Cart)"] --> API["FastAPI App (app/main.py)"]
    MCPClient["MCP Client (Claude / Cursor / Inspector)"] -->|"Streamable HTTP /mcp + Bearer + Origin"| GW["MCPGatewayMiddleware (app/main.py)"]
    GW --> MCP["MCPServer 8 Tools (app/mcp_server.py)"]
    API --> Agent["Genie Agent (app/agent.py)"]
    API --> Family["Genie Family Cart (app/family_cart.py)"]
    Agent --> Commerce["Commerce Service (app/commerce.py)"]
    MCP --> Commerce
    Commerce --> Guard["Shared Guardrails (app/guardrails.py)"]
    Family --> Guard
    Commerce --> DB[("SQLite WAL (app/db.py)")]
    Family --> DB
```

## Confirmation & Order Flow

```mermaid
sequenceDiagram
    participant U as User / MCP Client
    participant C as Commerce & Guardrails
    participant DB as SQLite WAL
    U->>C: add_to_cart(dish_id, qty)
    C->>C: Check unknown allergens, diet, allergen synonyms, IST open_hours, 1-restaurant rule
    C->>DB: Upsert cart_items, bump carts.version
    U->>C: preview_order(address)
    C->>C: Re-verify items & live prices, compute cart_hash, check > ₹2,000 / budget
    C->>DB: Store single-use expiring confirmation_id bound to (user, cart_version, cart_hash)
    C-->>U: Return preview + confirmation_id
    U->>C: place_order(confirmation_id, confirm_high_value)
    C->>DB: Verify unused, unexpired, matching cart_version & cart_hash -> create PLACED order
```

## Data Model & Precision

- **Integer Paise:** Every dish price (`price_paise`), subtotal, 5% GST (`(subtotal * 500 + 5000) // 10000`), ₹30 delivery fee (`3000`), and Family Cart member share is computed in integer paise so splits reconcile to the exact paisa.
- **SQLite WAL Schema (`app/db.py`):**
  - `users`, `tokens` (`scrypt` passwords, SHA-256 hashed opaque bearer tokens, `is_eval_locked` flag)
  - `restaurants`, `dishes` (seeded from `twiggy_genie_v1`; raw `description` stripped before storage and replaced by sanitized `summary`)
  - `carts`, `cart_items`, `confirmations`, `orders`, `chat_sessions`
  - `family_tables`, `family_members`, `family_items`

## Key Design Trade-offs

1. **Confirmation ID in Code (`confirmations` table):** Prompts alone cannot guarantee the LLM won't place an order prematurely or reuse stale prices. Storing a cryptographically random, expiring, single-use `confirmation_id` bound to `(user_id, cart_version, cart_hash, address)` makes unconfirmed or stale placement impossible at the persistence boundary.
2. **Restart-Safe Order Lifecycle:** Instead of ephemeral `asyncio.create_task` sleep loops that vanish on PaaS restarts, `orders.placed_at` is persisted in SQLite and `_compute_lifecycle_status()` advances `PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED` deterministically on read.
3. **Stateless Streamable HTTP `/mcp`:** `MCPGatewayMiddleware` handles `/mcp` and `/mcp/` directly without Starlette `307` redirects, enforces `Origin` (`403`) and Bearer auth (`401`), and passes per-request user context via `contextvars` to `StreamableHTTPSessionManager(stateless=True)`.
4. **Prompt-Injection Defense:** Restaurant descriptions from the 8 injected entries (`R007, R023, R041, R058, R077, R096, R111, R118`) are sanitized during seeding (`app/seed.py`) and never returned in API, MCP, or LLM context.
