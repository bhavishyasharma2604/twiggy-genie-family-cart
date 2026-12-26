"""Tests for Genie Family Cart: conflict resolution, exact paise ledger, XSS escaping, approvals."""

from __future__ import annotations

from app.config import Settings
from app.db import db_session


def test_family_cart_conflicts_ledger_approvals_and_xss(client, test_settings: Settings) -> None:
    # Host creates a family table
    host_tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 2000},
    ).json()["token"]
    host_headers = {"Authorization": f"Bearer {host_tok}"}

    created = client.post(
        "/api/family/tables",
        headers=host_headers,
        json={"title": "Sharma Family Dinner", "city": "Bengaluru", "host_nickname": "Mom", "host_max_spice": 4},
    )
    assert created.status_code == 200
    share_code = created.json()["share_code"]
    mom_id = created.json()["host_member_id"]

    # Dad joins (Jain), Kid joins (mild max_spice=2, sub-budget ₹200), XSS nickname sanitized
    dad = client.post(
        f"/api/family/tables/{share_code}/join",
        json={"nickname": "Dad<script>alert(1)</script>", "diet": "jain", "allergens": [], "max_spice": 3},
    ).json()
    dad_id = dad["member_id"]
    assert "<script>" not in dad["nickname"]

    kid = client.post(
        f"/api/family/tables/{share_code}/join",
        json={"nickname": "Aryan", "diet": "veg", "allergens": ["peanut"], "max_spice": 2, "sub_budget_rupees": 200},
    ).json()
    kid_id = kid["member_id"]

    # Find a non-jain veg dish (e.g. D0001 Mysore Masala Dosa: veg, jain=False, spice=4) -> blocked for Dad & Kid!
    conflict_resp = client.post(
        f"/api/family/tables/{share_code}/items",
        json={
            "member_id": mom_id,
            "dish_id": "D0001",
            "quantity": 1,
            "beneficiary_member_ids": [mom_id, dad_id, kid_id],
        },
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["code"] == "FAMILY_CONFLICT"
    assert "jain" in conflict_resp.json()["detail"].lower()

    # Find a dish safe for all 3 at R001 (veg, jain_friendly=1, spice<=2, no peanut)
    with db_session(test_settings.database_path) as conn:
        safe_dish = conn.execute(
            """
            SELECT id FROM dishes
            WHERE restaurant_id = 'R001' AND veg_type = 'veg' AND jain_friendly = 1
              AND spice_level <= 2 AND allergens_json NOT LIKE '%peanut%'
            LIMIT 1
            """
        ).fetchone()
    if not safe_dish:
        with db_session(test_settings.database_path) as conn:
            safe_dish = conn.execute(
                """
                SELECT d.id FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE r.is_open = 1 AND r.city = 'Bengaluru' AND d.veg_type = 'veg'
                  AND d.jain_friendly = 1 AND d.spice_level <= 2 AND d.allergens_json NOT LIKE '%peanut%'
                LIMIT 1
                """
            ).fetchone()
    assert safe_dish is not None

    ok_add = client.post(
        f"/api/family/tables/{share_code}/items",
        json={
            "member_id": mom_id,
            "dish_id": safe_dish["id"],
            "quantity": 2,
            "beneficiary_member_ids": [mom_id, dad_id, kid_id],
        },
    )
    assert ok_add.status_code == 200
    ledger = ok_add.json()["ledger"]

    # Exact integer paise sum across all members == grand_total_paise
    sum_shares = sum(m["total_share_paise"] for m in ledger["members"])
    assert sum_shares == ledger["grand_total_paise"]

    # Host cannot place before all members approve
    place_unapproved = client.post(
        f"/api/family/tables/{share_code}/place",
        headers=host_headers,
        json={"confirm_high_value": False},
    )
    assert place_unapproved.status_code == 409
    assert place_unapproved.json()["code"] == "FAMILY_APPROVAL_REQUIRED"

    # All members approve
    for mid in (mom_id, dad_id, kid_id):
        assert client.post(f"/api/family/tables/{share_code}/approve", json={"member_id": mid}).status_code == 200

    # Adding another item invalidates approvals
    ok_add2 = client.post(
        f"/api/family/tables/{share_code}/items",
        json={
            "member_id": mom_id,
            "dish_id": safe_dish["id"],
            "quantity": 1,
            "beneficiary_member_ids": [mom_id],
        },
    )
    assert ok_add2.status_code == 200
    assert ok_add2.json()["ledger"]["all_approved"] is False

    # Re-approve all & place order
    for mid in (mom_id, dad_id, kid_id):
        client.post(f"/api/family/tables/{share_code}/approve", json={"member_id": mid})
    placed = client.post(
        f"/api/family/tables/{share_code}/place",
        headers=host_headers,
        json={"confirm_high_value": True},
    )
    assert placed.status_code == 200
    assert placed.json()["order"]["status"] == "PLACED"


def test_family_invalid_link_returns_404(client) -> None:
    resp = client.get("/api/family/tables/fam_does_not_exist")
    assert resp.status_code == 404
