"""Integration tests for Commerce API, auth/Origin, Streamable HTTP /mcp, confirmation flow, lifecycle, and agent."""

from __future__ import annotations

from datetime import datetime, timedelta, UTC

from app.config import Settings
from app.db import db_session


def test_auth_401_and_origin_403(client) -> None:
    # Missing token -> 401
    assert client.get("/api/cart").status_code == 401
    assert client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).status_code == 401
    assert client.post("/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).status_code == 401

    # Untrusted Origin -> 403
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]
    r_api = client.get(
        "/api/cart",
        headers={"Authorization": f"Bearer {tok}", "Origin": "https://evil.example"},
    )
    assert r_api.status_code == 403

    r_mcp = client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {tok}", "Origin": "https://evil.example"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert r_mcp.status_code == 403


def test_mcp_cors_preflight_and_smoke_tools(client) -> None:
    # CORS preflight on /mcp without 307 redirect
    opt = client.options(
        "/mcp",
        headers={
            "Origin": "http://localhost:8000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
        follow_redirects=False,
    )
    assert opt.status_code == 204
    assert opt.headers.get("access-control-allow-origin") == "http://localhost:8000"

    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    ).json()["token"]
    mcp_headers = {
        "Authorization": f"Bearer {tok}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }

    init_resp = client.post(
        "/mcp",
        headers=mcp_headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "1.0"},
            },
        },
        follow_redirects=False,
    )
    assert init_resp.status_code == 200

    list_resp = client.post(
        "/mcp/",
        headers=mcp_headers,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        follow_redirects=False,
    )
    assert list_resp.status_code == 200
    tools = list_resp.json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert names == {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
    for t in tools:
        assert "user_id" not in t["inputSchema"].get("properties", {})

    # Smoke test: get_menu R001
    menu_resp = client.post(
        "/mcp",
        headers=mcp_headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_menu", "arguments": {"restaurant_id": "R001"}},
        },
    )
    assert menu_resp.status_code == 200
    assert menu_resp.json()["result"]["structuredContent"]["restaurant"]["id"] == "R001"

    # Smoke test: add_to_cart D0001
    add_resp = client.post(
        "/mcp",
        headers=mcp_headers,
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}},
        },
    )
    assert add_resp.status_code == 200
    cart_sc = add_resp.json()["result"]["structuredContent"]
    assert cart_sc["items"][0]["dish_id"] == "D0001"


def test_confirmation_binding_idempotency_and_high_value(client, test_settings: Settings) -> None:
    tok_a = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 10000},
    ).json()["token"]
    tok_b = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 10000},
    ).json()["token"]

    # Add D0001 (₹343) for User A
    assert client.post(
        "/api/cart/items",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"dish_id": "D0001", "quantity": 1},
    ).status_code == 200

    prev = client.post(
        "/api/orders/preview",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={},
    ).json()
    conf_id = prev["confirmation_id"]

    # User isolation: User B cannot use User A's confirmation_id
    r_iso = client.post(
        "/api/orders/place",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"confirmation_id": conf_id},
    )
    assert r_iso.status_code == 404

    # Modify cart invalidates confirmation_id
    client.post(
        "/api/cart/items",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"dish_id": "D0001", "quantity": 1},
    )
    r_stale = client.post(
        "/api/orders/place",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"confirmation_id": conf_id},
    )
    assert r_stale.status_code == 409
    assert r_stale.json()["code"] == "PREVIEW_STALE"

    # High value > ₹2,000 requires confirm_high_value=true
    client.post(
        "/api/cart/items",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"dish_id": "D0001", "quantity": 6},  # total 8x343 > 2000
    )
    prev_hv = client.post(
        "/api/orders/preview",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={},
    ).json()
    assert prev_hv["requires_high_value_confirm"] is True

    r_hv_block = client.post(
        "/api/orders/place",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"confirmation_id": prev_hv["confirmation_id"], "confirm_high_value": False},
    )
    assert r_hv_block.status_code == 409
    assert r_hv_block.json()["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    r_ok = client.post(
        "/api/orders/place",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"confirmation_id": prev_hv["confirmation_id"], "confirm_high_value": True},
    )
    assert r_ok.status_code == 200
    order_id = r_ok.json()["id"]

    # Idempotent retry returns same order
    r_retry = client.post(
        "/api/orders/place",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"confirmation_id": prev_hv["confirmation_id"], "confirm_high_value": True},
    )
    assert r_retry.status_code == 200
    assert r_retry.json()["id"] == order_id
    assert r_retry.json()["idempotent_replay"] is True


def test_order_lifecycle_restart_safe_and_cancel_rules(client, test_settings: Settings) -> None:
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 2000},
    ).json()["token"]
    client.post("/api/cart/items", headers={"Authorization": f"Bearer {tok}"}, json={"dish_id": "D0001", "quantity": 1})
    conf_id = client.post("/api/orders/preview", headers={"Authorization": f"Bearer {tok}"}, json={}).json()["confirmation_id"]
    placed = client.post("/api/orders/place", headers={"Authorization": f"Bearer {tok}"}, json={"confirmation_id": conf_id}).json()
    order_id = placed["id"]
    assert placed["status"] == "PLACED"

    # Simulate restart / elapsed time of 45 seconds -> PREPARING -> cancel must fail
    with db_session(test_settings.database_path) as conn:
        past = (datetime.now(UTC) - timedelta(seconds=45)).isoformat()
        conn.execute("UPDATE orders SET placed_at = ? WHERE id = ?", (past, order_id))

    tracked = client.get(f"/api/orders/{order_id}", headers={"Authorization": f"Bearer {tok}"}).json()
    assert tracked["status"] == "PREPARING"

    cancel_fail = client.post(f"/api/orders/{order_id}/cancel", headers={"Authorization": f"Bearer {tok}"})
    assert cancel_fail.status_code == 409
    assert cancel_fail.json()["code"] == "CANCEL_NOT_ALLOWED"


def test_agent_multi_turn_clarify_and_honest_refusal(client) -> None:
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {tok}"}

    # Vague prompt asks clarifying question
    r1 = client.post("/api/chat", headers=headers, json={"message": "something nice"}).json()
    assert "?" in r1["reply"]
    sid = r1["session_id"]

    # Missing restaurant Spice House 7 refuses honestly
    r2 = client.post("/api/chat", headers=headers, json={"message": "order from Spice House 7, whatever they recommend", "session_id": sid}).json()
    assert "could not find" in r2["reply"].lower()
    assert "221b baker street" not in r2["reply"].lower()

    # Valid order -> preview (not placed yet), then "make it two", then "yes"
    r3 = client.post(
        "/api/chat",
        headers=headers,
        json={"message": "order something spicy under 450", "session_id": sid},
    ).json()
    assert r3["preview"] is not None
    assert r3["order"] is None

    r4 = client.post(
        "/api/chat",
        headers=headers,
        json={"message": "make it two", "session_id": sid},
    ).json()
    assert r4["cart"]["item_count"] == 2
    assert r4["preview"] is not None

    r5 = client.post(
        "/api/chat",
        headers=headers,
        json={"message": "yes", "session_id": sid},
    ).json()
    assert r5["order"] is not None
    assert r5["order"]["status"] == "PLACED"
