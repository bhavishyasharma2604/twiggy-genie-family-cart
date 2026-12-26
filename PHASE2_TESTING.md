# Phase 2 Bonus Testing — Genie Family Cart

## Scope Tested (`tests/test_family_cart.py`)
1. **Household Creation & Share Code:** Host creates a table (`fam_<token>`); invalid share codes return `404` (`test_family_invalid_link_returns_404`).
2. **Nickname Sanitization:** XSS/script tags like `Dad<script>alert(1)</script>` are stripped/HTML-escaped (`sanitize_nickname`).
3. **Multi-Member Conflict Resolution (`FAMILY_CONFLICT`):**
   - Dad (`jain`), Mom (`veg`, `max_spice=4`), Aryan (`veg`, `peanut`, `max_spice=2`, sub-budget ₹200).
   - Adding `D0001` (Mysore Masala Dosa, `jain=False`, `spice=4`) for all 3 raises `409 FAMILY_CONFLICT` naming Dad & Aryan and lists safe same-restaurant alternatives.
4. **Exact Integer-Paise Ledger:** Shared items + 5% GST + ₹30 delivery fee split deterministically so `sum(member.total_share_paise) == ledger.grand_total_paise` with zero rounding drift.
5. **Approval Invalidation & Host Gate:** Adding/removing items increments `table.version` and clears prior member approvals (`all_approved=False`); host `place_family_order` is blocked (`409 FAMILY_APPROVAL_REQUIRED`) until every member approves the current version, and enforces `confirm_high_value=True` above ₹2,000.
