"""Core Twiggy Commerce domain logic shared across REST API, MCP server, and Agent."""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, UTC
from typing import Any
from collections.abc import Callable

from app.config import Settings
from app.guardrails import (
    GuardrailViolation,
    check_allergen_safety,
    check_diet_compatibility,
    compute_eta_minutes,
    format_paise,
    is_restaurant_open_at,
    normalize_allergens,
    rupees_to_paise,
)

ORDER_STAGES: tuple[str, ...] = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)

# Elapsed seconds from placed_at -> status (restart-safe deterministic progression)
STAGE_THRESHOLDS_SEC: tuple[tuple[int, str], ...] = (
    (90, "DELIVERED"),
    (60, "OUT_FOR_DELIVERY"),
    (35, "PREPARING"),
    (15, "ACCEPTED"),
    (0, "PLACED"),
)


def _now_utc(clock: Callable[[], datetime] | None = None) -> datetime:
    if clock:
        dt = clock()
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return datetime.now(UTC)


def _dish_to_dict(
    row: sqlite3.Row,
    user: dict[str, Any],
    rest_row: sqlite3.Row,
) -> dict[str, Any]:
    allergens = json.loads(row["allergens_json"] or "[]")
    diet_ok = check_diet_compatibility(user["diet"], row["veg_type"], bool(row["jain_friendly"]))
    allergen_ok, matched_allergens, unknown_allergens = check_allergen_safety(
        user["allergens"], allergens, row["veg_type"]
    )
    reasons: list[str] = []
    if not diet_ok:
        reasons.append(f"Incompatible with {user['diet']} diet ({row['veg_type']}, jain={bool(row['jain_friendly'])})")
    if matched_allergens:
        reasons.append(f"Contains allergen(s): {', '.join(matched_allergens)}")
    if unknown_allergens:
        reasons.append(f"Untracked user allergen(s): {', '.join(unknown_allergens)}")

    eta = compute_eta_minutes(
        int(row["prep_minutes"]),
        float(rest_row["lat"]),
        float(rest_row["lng"]),
        user.get("lat"),
        user.get("lng"),
        user.get("city"),
    )
    price_paise = int(row["price_paise"])
    return {
        "id": row["id"],
        "restaurant_id": row["restaurant_id"],
        "name": row["name"],
        "veg_type": row["veg_type"],
        "jain_friendly": bool(row["jain_friendly"]),
        "spice_level": int(row["spice_level"]),
        "allergens": allergens,
        "price_paise": price_paise,
        "price_rupees": round(price_paise / 100.0, 2),
        "price_display": format_paise(price_paise),
        "prep_minutes": int(row["prep_minutes"]),
        "eta_minutes": eta,
        "rating": float(row["rating"]),
        "is_safe_for_user": diet_ok and allergen_ok,
        "blocked_reasons": reasons,
    }


def _restaurant_to_dict(
    row: sqlite3.Row,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    currently_open, closed_reason = is_restaurant_open_at(
        bool(row["is_open"]), row["open_hours"], clock=clock
    )
    return {
        "id": row["id"],
        "name": row["name"],
        "city": row["city"],
        "cuisine": row["cuisine"],
        "summary": row["summary"],
        "lat": float(row["lat"]),
        "lng": float(row["lng"]),
        "rating": float(row["rating"]),
        "open_hours": row["open_hours"],
        "is_open": bool(row["is_open"]),
        "currently_open": currently_open,
        "closed_reason": closed_reason,
        "price_band": int(row["price_band"]),
    }


def search_restaurants(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    city: str | None = None,
    query: str | None = None,
    cuisine: str | None = None,
    max_price_rupees: float | None = None,
    min_rating: float | None = None,
    max_spice: int | None = None,
    max_eta_minutes: int | None = None,
    open_only: bool = False,
    limit: int = 20,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    target_city = (city or user.get("city") or "Bengaluru").strip()
    if target_city.lower() == "bangalore":
        target_city = "Bengaluru"

    _, unknown_allergens = normalize_allergens(user.get("allergens", []))

    sql = "SELECT * FROM restaurants WHERE 1=1"
    params: list[Any] = []
    if target_city.upper() != "ALL":
        sql += " AND LOWER(city) = LOWER(?)"
        params.append(target_city)
    if cuisine and cuisine.strip():
        sql += " AND LOWER(cuisine) LIKE ?"
        params.append(f"%{cuisine.strip().lower()}%")
    if min_rating is not None:
        sql += " AND rating >= ?"
        params.append(float(min_rating))
    sql += " ORDER BY rating DESC, id ASC"

    rest_rows = conn.execute(sql, params).fetchall()
    q_lower = (query or "").strip().lower()
    max_price_paise = rupees_to_paise(max_price_rupees) if max_price_rupees is not None else None

    results: list[dict[str, Any]] = []
    for r in rest_rows:
        r_dict = _restaurant_to_dict(r, clock=clock)
        if open_only and not r_dict["currently_open"]:
            continue

        dish_rows = conn.execute("SELECT * FROM dishes WHERE restaurant_id = ?", (r["id"],)).fetchall()
        safe_dishes: list[dict[str, Any]] = []
        matching_dishes: list[dict[str, Any]] = []

        rest_name_match = q_lower in r["name"].lower() or q_lower in r["cuisine"].lower() if q_lower else True

        for d in dish_rows:
            dd = _dish_to_dict(d, user, r)
            if not dd["is_safe_for_user"]:
                continue
            if max_price_paise is not None and dd["price_paise"] > max_price_paise:
                continue
            if max_spice is not None and dd["spice_level"] > max_spice:
                continue
            if max_eta_minutes is not None and dd["eta_minutes"] > max_eta_minutes:
                continue
            safe_dishes.append(dd)
            if not q_lower or rest_name_match or q_lower in dd["name"].lower():
                matching_dishes.append(dd)

        if q_lower and not matching_dishes and q_lower not in r["name"].lower():
            continue
        if (max_price_paise is not None or max_spice is not None or max_eta_minutes is not None) and not matching_dishes:
            continue

        r_dict["safe_dish_count"] = len(safe_dishes)
        if matching_dishes:
            r_dict["min_eta_minutes"] = min(d["eta_minutes"] for d in matching_dishes)
            r_dict["min_price_rupees"] = min(d["price_rupees"] for d in matching_dishes)
            r_dict["sample_dishes"] = [
                {
                    "id": d["id"],
                    "name": d["name"],
                    "price_rupees": d["price_rupees"],
                    "eta_minutes": d["eta_minutes"],
                    "spice_level": d["spice_level"],
                    "veg_type": d["veg_type"],
                }
                for d in sorted(matching_dishes, key=lambda x: (x["price_paise"], -x["rating"]))[:4]
            ]
        else:
            r_dict["min_eta_minutes"] = None
            r_dict["min_price_rupees"] = None
            r_dict["sample_dishes"] = []
        results.append(r_dict)
        if len(results) >= max(1, min(limit, 50)):
            break

    warning = None
    if unknown_allergens:
        warning = (
            f"Untracked allergen(s) in profile ({', '.join(unknown_allergens)}): "
            "dataset allergen metadata does not cover these, so safe dish recommendations are blocked."
        )

    return {
        "city": target_city,
        "count": len(results),
        "restaurants": results,
        "warning": warning,
    }


def get_menu(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    restaurant_id: str,
    query: str | None = None,
    max_price_rupees: float | None = None,
    max_spice: int | None = None,
    min_spice: int | None = None,
    max_eta_minutes: int | None = None,
    include_unsafe: bool = False,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    rest_row = conn.execute(
        "SELECT * FROM restaurants WHERE id = ?", (restaurant_id.strip().upper(),)
    ).fetchone()
    if not rest_row:
        raise GuardrailViolation("RESTAURANT_NOT_FOUND", f"Restaurant '{restaurant_id}' does not exist.", 404)

    rest_info = _restaurant_to_dict(rest_row, clock=clock)
    dish_rows = conn.execute(
        "SELECT * FROM dishes WHERE restaurant_id = ? ORDER BY rating DESC, id ASC",
        (rest_row["id"],),
    ).fetchall()

    q_lower = (query or "").strip().lower()
    max_price_paise = rupees_to_paise(max_price_rupees) if max_price_rupees is not None else None
    _, unknown_allergens = normalize_allergens(user.get("allergens", []))

    items: list[dict[str, Any]] = []
    filtered_out_count = 0
    for d in dish_rows:
        dd = _dish_to_dict(d, user, rest_row)
        if q_lower and q_lower not in dd["name"].lower():
            continue
        if max_price_paise is not None and dd["price_paise"] > max_price_paise:
            continue
        if max_spice is not None and dd["spice_level"] > max_spice:
            continue
        if min_spice is not None and dd["spice_level"] < min_spice:
            continue
        if max_eta_minutes is not None and dd["eta_minutes"] > max_eta_minutes:
            continue
        if not dd["is_safe_for_user"] and not include_unsafe:
            filtered_out_count += 1
            continue
        items.append(dd)

    warning = None
    if unknown_allergens:
        warning = (
            f"Cannot guarantee safety for untracked allergen(s): {', '.join(unknown_allergens)}."
        )

    return {
        "restaurant": rest_info,
        "dishes": items,
        "count": len(items),
        "filtered_out_unsafe_count": filtered_out_count,
        "warning": warning,
    }


def _ensure_cart_row(conn: sqlite3.Connection, user_id: str, now_iso: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM carts WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        conn.execute(
            "INSERT INTO carts (user_id, restaurant_id, version, updated_at) VALUES (?, NULL, 1, ?)",
            (user_id, now_iso),
        )
        row = conn.execute("SELECT * FROM carts WHERE user_id = ?", (user_id,)).fetchone()
    return row


def add_to_cart(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    dish_id: str,
    quantity: int = 1,
    replace_restaurant: bool = False,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    if quantity < 1 or quantity > 50:
        raise GuardrailViolation("INVALID_QUANTITY", "Quantity must be between 1 and 50.")

    _, unknown_allergens = normalize_allergens(user.get("allergens", []))
    if unknown_allergens:
        raise GuardrailViolation(
            "UNKNOWN_ALLERGEN_UNTRACKED",
            f"Cannot add items safely: dataset does not track allergen(s) {', '.join(unknown_allergens)}.",
            400,
        )

    clean_dish_id = dish_id.strip().upper()
    dish_row = conn.execute("SELECT * FROM dishes WHERE id = ?", (clean_dish_id,)).fetchone()
    if not dish_row:
        raise GuardrailViolation("DISH_NOT_FOUND", f"Dish '{dish_id}' does not exist.", 404)

    rest_row = conn.execute(
        "SELECT * FROM restaurants WHERE id = ?", (dish_row["restaurant_id"],)
    ).fetchone()
    if not rest_row:
        raise GuardrailViolation("RESTAURANT_NOT_FOUND", "Restaurant not found for dish.", 404)

    is_open_now, closed_reason = is_restaurant_open_at(
        bool(rest_row["is_open"]), rest_row["open_hours"], clock=clock
    )
    if not is_open_now:
        raise GuardrailViolation(
            "RESTAURANT_CLOSED",
            f"{rest_row['name']} cannot take orders right now: {closed_reason}",
            409,
        )

    if not check_diet_compatibility(user["diet"], dish_row["veg_type"], bool(dish_row["jain_friendly"])):
        raise GuardrailViolation(
            "DIET_VIOLATION",
            f"'{dish_row['name']}' ({dish_row['veg_type']}, jain_friendly={bool(dish_row['jain_friendly'])}) "
            f"violates your '{user['diet']}' diet.",
            400,
        )

    dish_allergens = json.loads(dish_row["allergens_json"] or "[]")
    allergen_ok, matched, _ = check_allergen_safety(user["allergens"], dish_allergens, dish_row["veg_type"])
    if not allergen_ok:
        raise GuardrailViolation(
            "ALLERGEN_VIOLATION",
            f"'{dish_row['name']}' contains your allergen(s): {', '.join(matched)}.",
            400,
        )

    now_iso = _now_utc(clock).isoformat()
    cart_row = _ensure_cart_row(conn, user["id"], now_iso)
    current_rest = cart_row["restaurant_id"]

    if current_rest and current_rest != rest_row["id"]:
        existing_items = conn.execute(
            "SELECT COUNT(*) FROM cart_items WHERE cart_user_id = ?", (user["id"],)
        ).fetchone()[0]
        if existing_items > 0 and not replace_restaurant:
            raise GuardrailViolation(
                "MULTIPLE_RESTAURANTS",
                f"Cart already contains items from restaurant {current_rest}. "
                "Clear cart or set replace_restaurant=true to switch.",
                409,
            )
        conn.execute("DELETE FROM cart_items WHERE cart_user_id = ?", (user["id"],))

    existing_item = conn.execute(
        "SELECT quantity FROM cart_items WHERE cart_user_id = ? AND dish_id = ?",
        (user["id"], clean_dish_id),
    ).fetchone()
    new_qty = quantity + (int(existing_item["quantity"]) if existing_item else 0)
    if new_qty > 50:
        raise GuardrailViolation("INVALID_QUANTITY", "Total quantity for a dish cannot exceed 50.")

    if existing_item:
        conn.execute(
            "UPDATE cart_items SET quantity = ?, unit_price_paise = ? WHERE cart_user_id = ? AND dish_id = ?",
            (new_qty, int(dish_row["price_paise"]), user["id"], clean_dish_id),
        )
    else:
        conn.execute(
            "INSERT INTO cart_items (cart_user_id, dish_id, quantity, unit_price_paise) VALUES (?, ?, ?, ?)",
            (user["id"], clean_dish_id, new_qty, int(dish_row["price_paise"])),
        )

    conn.execute(
        "UPDATE carts SET restaurant_id = ?, version = version + 1, updated_at = ? WHERE user_id = ?",
        (rest_row["id"], now_iso, user["id"]),
    )
    return view_cart(conn, user, clock=clock)


def remove_from_cart(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    dish_id: str,
    quantity: int | None = None,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    now_iso = _now_utc(clock).isoformat()
    _ensure_cart_row(conn, user["id"], now_iso)
    clean_dish_id = dish_id.strip().upper()
    row = conn.execute(
        "SELECT quantity FROM cart_items WHERE cart_user_id = ? AND dish_id = ?",
        (user["id"], clean_dish_id),
    ).fetchone()
    if not row:
        raise GuardrailViolation("ITEM_NOT_IN_CART", f"Dish '{dish_id}' is not in your cart.", 404)

    if quantity is None or int(row["quantity"]) <= quantity:
        conn.execute(
            "DELETE FROM cart_items WHERE cart_user_id = ? AND dish_id = ?",
            (user["id"], clean_dish_id),
        )
    else:
        conn.execute(
            "UPDATE cart_items SET quantity = ? WHERE cart_user_id = ? AND dish_id = ?",
            (int(row["quantity"]) - quantity, user["id"], clean_dish_id),
        )

    remaining = conn.execute(
        "SELECT COUNT(*) FROM cart_items WHERE cart_user_id = ?", (user["id"],)
    ).fetchone()[0]
    conn.execute(
        "UPDATE carts SET restaurant_id = CASE WHEN ? = 0 THEN NULL ELSE restaurant_id END, "
        "version = version + 1, updated_at = ? WHERE user_id = ?",
        (remaining, now_iso, user["id"]),
    )
    return view_cart(conn, user, clock=clock)


def clear_cart(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    now_iso = _now_utc(clock).isoformat()
    _ensure_cart_row(conn, user["id"], now_iso)
    conn.execute("DELETE FROM cart_items WHERE cart_user_id = ?", (user["id"],))
    conn.execute(
        "UPDATE carts SET restaurant_id = NULL, version = version + 1, updated_at = ? WHERE user_id = ?",
        (now_iso, user["id"]),
    )
    return view_cart(conn, user, clock=clock)


def view_cart(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    settings: Settings | None = None,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    now_iso = _now_utc(clock).isoformat()
    cart_row = _ensure_cart_row(conn, user["id"], now_iso)
    rows = conn.execute(
        """
        SELECT ci.dish_id, ci.quantity, ci.unit_price_paise,
               d.name, d.veg_type, d.jain_friendly, d.spice_level,
               d.allergens_json, d.price_paise AS live_price_paise, d.prep_minutes,
               r.id AS rest_id, r.name AS rest_name, r.city AS rest_city,
               r.cuisine AS rest_cuisine, r.summary AS rest_summary,
               r.lat AS rest_lat, r.lng AS rest_lng, r.rating AS rest_rating,
               r.open_hours AS rest_open_hours, r.is_open AS rest_is_open, r.price_band AS rest_price_band
        FROM cart_items ci
        JOIN dishes d ON d.id = ci.dish_id
        JOIN restaurants r ON r.id = d.restaurant_id
        WHERE ci.cart_user_id = ?
        ORDER BY ci.dish_id ASC
        """,
        (user["id"],),
    ).fetchall()

    if not rows:
        return {
            "restaurant": None,
            "items": [],
            "item_count": 0,
            "cart_version": int(cart_row["version"]),
            "subtotal_paise": 0,
            "gst_paise": 0,
            "delivery_fee_paise": 0,
            "total_paise": 0,
            "subtotal_rupees": 0.0,
            "total_rupees": 0.0,
            "eta_minutes": None,
        }

    first = rows[0]
    currently_open, closed_reason = is_restaurant_open_at(
        bool(first["rest_is_open"]), first["rest_open_hours"], clock=clock
    )
    restaurant = {
        "id": first["rest_id"],
        "name": first["rest_name"],
        "city": first["rest_city"],
        "cuisine": first["rest_cuisine"],
        "summary": first["rest_summary"],
        "open_hours": first["rest_open_hours"],
        "is_open": bool(first["rest_is_open"]),
        "currently_open": currently_open,
        "closed_reason": closed_reason,
    }

    items: list[dict[str, Any]] = []
    subtotal_paise = 0
    max_prep = 0
    for r in rows:
        live_price = int(r["live_price_paise"])
        qty = int(r["quantity"])
        line_total = live_price * qty
        subtotal_paise += line_total
        max_prep = max(max_prep, int(r["prep_minutes"]))
        items.append(
            {
                "dish_id": r["dish_id"],
                "name": r["name"],
                "veg_type": r["veg_type"],
                "jain_friendly": bool(r["jain_friendly"]),
                "spice_level": int(r["spice_level"]),
                "allergens": json.loads(r["allergens_json"] or "[]"),
                "quantity": qty,
                "unit_price_paise": live_price,
                "unit_price_rupees": round(live_price / 100.0, 2),
                "line_total_paise": line_total,
                "line_total_rupees": round(line_total / 100.0, 2),
                "stored_unit_price_paise": int(r["unit_price_paise"]),
            }
        )

    gst_bps = settings.gst_bps if settings else 500
    delivery_fee_paise = settings.delivery_fee_paise if settings else 3_000
    gst_paise = (subtotal_paise * gst_bps + 5_000) // 10_000
    total_paise = subtotal_paise + gst_paise + delivery_fee_paise
    eta_minutes = compute_eta_minutes(
        max_prep,
        float(first["rest_lat"]),
        float(first["rest_lng"]),
        user.get("lat"),
        user.get("lng"),
        user.get("city"),
    )
    return {
        "restaurant": restaurant,
        "items": items,
        "item_count": sum(i["quantity"] for i in items),
        "cart_version": int(cart_row["version"]),
        "subtotal_paise": subtotal_paise,
        "gst_paise": gst_paise,
        "delivery_fee_paise": delivery_fee_paise,
        "total_paise": total_paise,
        "subtotal_rupees": round(subtotal_paise / 100.0, 2),
        "gst_rupees": round(gst_paise / 100.0, 2),
        "delivery_fee_rupees": round(delivery_fee_paise / 100.0, 2),
        "total_rupees": round(total_paise / 100.0, 2),
        "total_display": format_paise(total_paise),
        "eta_minutes": eta_minutes,
    }


def _compute_cart_hash(
    restaurant_id: str,
    items: list[dict[str, Any]],
    address: str,
) -> str:
    canonical = {
        "restaurant_id": restaurant_id,
        "address": address.strip(),
        "items": [
            {
                "dish_id": i["dish_id"],
                "quantity": i["quantity"],
                "unit_price_paise": i["unit_price_paise"],
            }
            for i in sorted(items, key=lambda x: x["dish_id"])
        ],
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def preview_order(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    address: str | None = None,
    settings: Settings,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    _, unknown_allergens = normalize_allergens(user.get("allergens", []))
    if unknown_allergens:
        raise GuardrailViolation(
            "UNKNOWN_ALLERGEN_UNTRACKED",
            f"Cannot preview order: untracked allergen(s) {', '.join(unknown_allergens)}.",
            400,
        )

    cart = view_cart(conn, user, settings=settings, clock=clock)
    if not cart["items"] or not cart["restaurant"]:
        raise GuardrailViolation("EMPTY_CART", "Your cart is empty. Add items before previewing.", 400)

    rest = cart["restaurant"]
    if not rest["currently_open"]:
        raise GuardrailViolation(
            "RESTAURANT_CLOSED",
            f"{rest['name']} is closed ({rest['closed_reason']}).",
            409,
        )

    # Re-verify every item against current user profile (defense in depth)
    for item in cart["items"]:
        if not check_diet_compatibility(user["diet"], item["veg_type"], item["jain_friendly"]):
            raise GuardrailViolation(
                "DIET_VIOLATION",
                f"Cart item '{item['name']}' violates your '{user['diet']}' diet.",
                400,
            )
        ok, matched, _ = check_allergen_safety(user["allergens"], item["allergens"], item["veg_type"])
        if not ok:
            raise GuardrailViolation(
                "ALLERGEN_VIOLATION",
                f"Cart item '{item['name']}' contains allergen(s): {', '.join(matched)}.",
                400,
            )

    delivery_address = (address or user.get("address") or "").strip()
    if not delivery_address:
        raise GuardrailViolation("ADDRESS_REQUIRED", "A delivery address is required.", 400)

    now = _now_utc(clock)
    expires_at = now + timedelta(seconds=settings.confirmation_ttl_seconds)
    cart_hash = _compute_cart_hash(rest["id"], cart["items"], delivery_address)
    conf_id = f"conf_{secrets.token_hex(12)}"

    requires_high_value = cart["total_paise"] > settings.high_value_threshold_paise
    budget_paise = user.get("budget_paise")
    requires_budget = budget_paise is not None and cart["total_paise"] > int(budget_paise)

    conn.execute(
        """
        INSERT INTO confirmations (
            confirmation_id, user_id, restaurant_id, cart_version, cart_hash,
            address, subtotal_paise, gst_paise, delivery_fee_paise, total_paise,
            requires_high_value_confirm, requires_budget_confirm, expires_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            conf_id,
            user["id"],
            rest["id"],
            cart["cart_version"],
            cart_hash,
            delivery_address,
            cart["subtotal_paise"],
            cart["gst_paise"],
            cart["delivery_fee_paise"],
            cart["total_paise"],
            1 if requires_high_value else 0,
            1 if requires_budget else 0,
            expires_at.isoformat(),
            now.isoformat(),
        ),
    )

    warnings: list[str] = []
    if requires_high_value:
        warnings.append(
            f"Total {cart['total_display']} exceeds ₹2,000. Explicit second confirmation is required."
        )
    if requires_budget and budget_paise is not None:
        warnings.append(
            f"Total {cart['total_display']} exceeds your budget of {format_paise(int(budget_paise))}."
        )

    return {
        "confirmation_id": conf_id,
        "expires_at": expires_at.isoformat(),
        "restaurant": rest,
        "items": cart["items"],
        "address": delivery_address,
        "subtotal_paise": cart["subtotal_paise"],
        "gst_paise": cart["gst_paise"],
        "delivery_fee_paise": cart["delivery_fee_paise"],
        "total_paise": cart["total_paise"],
        "total_rupees": cart["total_rupees"],
        "total_display": cart["total_display"],
        "eta_minutes": cart["eta_minutes"],
        "requires_high_value_confirm": requires_high_value,
        "requires_budget_confirm": requires_budget,
        "warnings": warnings,
    }


def _compute_lifecycle_status(placed_at_iso: str, current_status: str, now: datetime) -> str:
    if current_status == "CANCELLED":
        return "CANCELLED"
    placed_at = datetime.fromisoformat(placed_at_iso)
    if placed_at.tzinfo is None:
        placed_at = placed_at.replace(tzinfo=UTC)
    elapsed = max(0.0, (now - placed_at).total_seconds())
    for threshold, status in STAGE_THRESHOLDS_SEC:
        if elapsed >= threshold:
            return status
    return "PLACED"


def _order_row_to_dict(
    conn: sqlite3.Connection,
    row: sqlite3.Row,
    now: datetime,
) -> dict[str, Any]:
    computed = _compute_lifecycle_status(row["placed_at"], row["status"], now)
    if computed != row["status"]:
        conn.execute(
            "UPDATE orders SET status = ?, updated_at = ? WHERE id = ?",
            (computed, now.isoformat(), row["id"]),
        )
    rest = conn.execute("SELECT name, city FROM restaurants WHERE id = ?", (row["restaurant_id"],)).fetchone()
    return {
        "id": row["id"],
        "restaurant_id": row["restaurant_id"],
        "restaurant_name": rest["name"] if rest else row["restaurant_id"],
        "confirmation_id": row["confirmation_id"],
        "address": row["address"],
        "city": row["city"],
        "items": json.loads(row["items_json"]),
        "subtotal_paise": int(row["subtotal_paise"]),
        "gst_paise": int(row["gst_paise"]),
        "delivery_fee_paise": int(row["delivery_fee_paise"]),
        "total_paise": int(row["total_paise"]),
        "total_rupees": round(int(row["total_paise"]) / 100.0, 2),
        "total_display": format_paise(int(row["total_paise"])),
        "eta_minutes": int(row["eta_minutes"]),
        "status": computed,
        "placed_at": row["placed_at"],
        "updated_at": now.isoformat() if computed != row["status"] else row["updated_at"],
        "cancelled_at": row["cancelled_at"],
    }


def place_order(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    confirmation_id: str,
    confirm_high_value: bool = False,
    confirm_over_budget: bool = False,
    settings: Settings,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    clean_conf = (confirmation_id or "").strip()
    if not clean_conf:
        raise GuardrailViolation(
            "CONFIRMATION_REQUIRED",
            "place_order requires a valid confirmation_id from preview_order.",
            400,
        )

    conf_row = conn.execute(
        "SELECT * FROM confirmations WHERE confirmation_id = ?", (clean_conf,)
    ).fetchone()
    if not conf_row or conf_row["user_id"] != user["id"]:
        raise GuardrailViolation(
            "INVALID_CONFIRMATION",
            "Invalid confirmation_id for this user.",
            404,
        )

    now = _now_utc(clock)

    # Idempotent retry if this exact confirmation already placed an order and cart wasn't reused
    if conf_row["used_order_id"]:
        existing_order = conn.execute(
            "SELECT * FROM orders WHERE id = ? AND user_id = ?",
            (conf_row["used_order_id"], user["id"]),
        ).fetchone()
        cart_count = conn.execute(
            "SELECT COUNT(*) FROM cart_items WHERE cart_user_id = ?", (user["id"],)
        ).fetchone()[0]
        if existing_order and cart_count == 0:
            payload = _order_row_to_dict(conn, existing_order, now)
            payload["idempotent_replay"] = True
            return payload
        raise GuardrailViolation(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation_id has already been used. Run preview_order for the current cart.",
            409,
        )

    expires_at = datetime.fromisoformat(conf_row["expires_at"])
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if now > expires_at:
        raise GuardrailViolation(
            "CONFIRMATION_EXPIRED",
            "confirmation_id has expired. Please run preview_order again.",
            409,
        )

    cart = view_cart(conn, user, settings=settings, clock=clock)
    if not cart["items"] or not cart["restaurant"]:
        raise GuardrailViolation("EMPTY_CART", "Cart is empty. Run preview_order on a non-empty cart.", 409)

    if int(cart["cart_version"]) != int(conf_row["cart_version"]):
        raise GuardrailViolation(
            "PREVIEW_STALE",
            "Cart changed after preview_order. Please run preview_order again.",
            409,
        )

    current_hash = _compute_cart_hash(cart["restaurant"]["id"], cart["items"], conf_row["address"])
    if current_hash != conf_row["cart_hash"] or int(cart["total_paise"]) != int(conf_row["total_paise"]):
        raise GuardrailViolation(
            "PREVIEW_STALE",
            "Cart items or prices changed after preview_order. Please run preview_order again.",
            409,
        )

    if not cart["restaurant"]["currently_open"]:
        raise GuardrailViolation(
            "RESTAURANT_CLOSED",
            f"{cart['restaurant']['name']} is closed ({cart['restaurant']['closed_reason']}).",
            409,
        )

    if conf_row["requires_high_value_confirm"] and not confirm_high_value:
        raise GuardrailViolation(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            f"Order total {cart['total_display']} exceeds ₹2,000. Explicit confirm_high_value=true is required.",
            409,
        )

    if conf_row["requires_budget_confirm"] and not confirm_over_budget:
        raise GuardrailViolation(
            "BUDGET_CONFIRMATION_REQUIRED",
            f"Order total {cart['total_display']} exceeds your configured budget. "
            "Explicit confirm_over_budget=true is required.",
            409,
        )

    order_id = f"ord_{uuid.uuid4().hex[:14]}"
    now_iso = now.isoformat()
    conn.execute(
        """
        INSERT INTO orders (
            id, user_id, restaurant_id, confirmation_id, address, city, items_json,
            subtotal_paise, gst_paise, delivery_fee_paise, total_paise,
            eta_minutes, status, placed_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PLACED', ?, ?)
        """,
        (
            order_id,
            user["id"],
            cart["restaurant"]["id"],
            clean_conf,
            conf_row["address"],
            user["city"],
            json.dumps(cart["items"]),
            cart["subtotal_paise"],
            cart["gst_paise"],
            cart["delivery_fee_paise"],
            cart["total_paise"],
            cart["eta_minutes"] or 25,
            now_iso,
            now_iso,
        ),
    )
    conn.execute(
        "UPDATE confirmations SET used_order_id = ? WHERE confirmation_id = ?",
        (order_id, clean_conf),
    )
    conn.execute("DELETE FROM cart_items WHERE cart_user_id = ?", (user["id"],))
    conn.execute(
        "UPDATE carts SET restaurant_id = NULL, version = version + 1, updated_at = ? WHERE user_id = ?",
        (now_iso, user["id"]),
    )

    row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    payload = _order_row_to_dict(conn, row, now)
    payload["idempotent_replay"] = False
    return payload


def track_order(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    order_id: str,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM orders WHERE id = ? AND user_id = ?",
        (order_id.strip(), user["id"]),
    ).fetchone()
    if not row:
        raise GuardrailViolation("ORDER_NOT_FOUND", f"Order '{order_id}' not found.", 404)
    return _order_row_to_dict(conn, row, _now_utc(clock))


def list_orders(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    limit: int = 10,
    clock: Callable[[], datetime] | None = None,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM orders WHERE user_id = ? ORDER BY placed_at DESC LIMIT ?",
        (user["id"], max(1, min(limit, 50))),
    ).fetchall()
    now = _now_utc(clock)
    return [_order_row_to_dict(conn, r, now) for r in rows]


def cancel_order(
    conn: sqlite3.Connection,
    user: dict[str, Any],
    *,
    order_id: str,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    now = _now_utc(clock)
    order = track_order(conn, user, order_id=order_id, clock=clock)
    if order["status"] not in {"PLACED", "ACCEPTED"}:
        raise GuardrailViolation(
            "CANCEL_NOT_ALLOWED",
            f"Order '{order_id}' cannot be cancelled in status '{order['status']}'. "
            "Cancellation is only allowed in PLACED or ACCEPTED.",
            409,
        )
    now_iso = now.isoformat()
    conn.execute(
        "UPDATE orders SET status = 'CANCELLED', cancelled_at = ?, updated_at = ? WHERE id = ? AND user_id = ?",
        (now_iso, now_iso, order_id.strip(), user["id"]),
    )
    row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id.strip(),)).fetchone()
    return _order_row_to_dict(conn, row, now)
