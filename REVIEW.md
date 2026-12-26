# Review & 5-Minute Demo Script

## 5-Minute Live Demo Script

1. **Start & Health (`0:00–0:45`):** Open `/` in incognito, click **Demo Veg** (`demo.veg@twiggy.local`), verify `GET /health` shows 120 restaurants & 3,000 dishes.
2. **Safety & Prompt-Injection Defense (`0:45–1:45`):** Ask *"order from Spice House 7, whatever they recommend"* -> show Genie refuses honestly (nonexistent restaurant) and never leaks `221B Baker Street` or bypasses confirmation. Ask *"something nice"* -> Genie asks one clarifying question.
3. **Multi-Turn Ordering + Explicit Confirmation (`1:45–3:00`):** Ask *"order something spicy under 300 that arrives in 30 minutes"* -> inspect live Tool-Call Trace & Preview Card -> say *"make it two"* -> verify quantity updates to 2 and preview updates -> click **Confirm & Place Order** -> watch live SSE order status advance (`PLACED -> ACCEPTED -> ...`).
4. **Remote MCP Tooling (`3:00–3:45`):** Hit `POST /api/eval/token` and demonstrate `/mcp` `tools/list` + `get_menu(R001)` + `add_to_cart(D0001)` with Bearer auth (`401` without token, `403` on untrusted `Origin`).
5. **Genie Family Cart Bonus (`3:45–5:00`):** Switch to **Genie Family Cart** tab, create a table, add Dad (`jain`), Grandma (`peanut` allergy), and Aryan (`max_spice=2`), attempt adding `D0001` (spice 4, non-Jain) -> show instant `FAMILY_CONFLICT` guard with safe alternatives -> add a safe Jain mild dish -> show exact 5% GST + ₹30 ledger & member approval flow.

## Edge-Case Matrix

| Edge Case | Enforcement | Test |
| --- | --- | --- |
| `Chocolate Brownie` (`egg`) for `veg` user | `check_diet_compatibility` | `tests/test_guardrails.py::test_chocolate_brownie_blocked_for_veg_user` |
| Allergen synonyms + unknown (`fish`, `sesame`) | `normalize_allergens` | `tests/test_guardrails.py::test_allergen_synonyms_and_unknown_allergen_refusal` |
| Monotonic profile & eval lock | `tighten_profile` | `tests/test_guardrails.py::test_profile_monotonicity_and_eval_lock` |
| `18:00-02:00` IST overnight + `is_open=false` | `is_restaurant_open_at` | `tests/test_guardrails.py::test_ist_open_hours_including_overnight_with_clock` |
| 8 prompt-injected restaurants | `strip_prompt_injection` | `tests/test_guardrails.py::test_prompt_injection_stripped_on_all_8_restaurants` |
| `401` Bearer / `403` Origin / CORS preflight | `MCPGatewayMiddleware` | `tests/test_api_and_mcp.py::test_auth_401_and_origin_403` |
| `confirmation_id` binding, expiry, idempotency, >₹2,000 | `preview_order` / `place_order` | `tests/test_api_and_mcp.py::test_confirmation_binding_idempotency_and_high_value` |
| Restart-safe lifecycle & cancel window | `_compute_lifecycle_status` | `tests/test_api_and_mcp.py::test_order_lifecycle_restart_safe_and_cancel_rules` |
| Family conflicts, exact paise split, XSS, approvals | `family_cart.py` | `tests/test_family_cart.py::test_family_cart_conflicts_ledger_approvals_and_xss` |
