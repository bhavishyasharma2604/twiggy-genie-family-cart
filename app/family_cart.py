"""Genie Family Cart: shared household ordering with code-level conflict resolution and exact paise ledger."""

from __future__ import annotations

import json
import secrets
import sqlite3
import uuid
from datetime import datetime, UTC
from typing import Any
from collections.abc import Callable

from app.commerce import _order_row_to_dict
from app.config import Settings
from app.guardrails import (
    GuardrailViolation,
    check_allergen_safety,
    check_diet_compatibility,
    compute_eta_minutes,
    format_paise,
    is_restaurant_open_at,
    normalize_allergens,
    normalize_diet,
    rupees_to_paise,
    sanitize_nickname,
)


def _now_utc(clock: Callable[[], datetime] | None = None) -> datetime:
    if clock:
        dt = clock()
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return datetime.now(UTC)


def _get_table_by_code(conn: sqlite3.Connection, share_code: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM family_tables WHERE share_code = ?", (share_code.strip(),)
    ).fetchone()
    if not row:
        raise GuardrailViolation("FAMILY_TABLE_NOT_FOUND", "Invalid or expired family share link.", 404)
    return row


def create_family_table(
    conn: sqlite3.Connection,
    host_user: dict[str, Any],
    *,
    title: str = "Family Dinner",
    city: str | None = None,
    address: str | None = None,
    host_nickname: str | None = None,
    host_max_spice: int = 5,
    host_sub_budget_rupees: float | None = None,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    if host_max_spice < 0 or host_max_spice > 5:
        raise GuardrailViolation("INVALID_SPICE", "max_spice must be between 0 and 5.")
    table_id = f"ft_{uuid.uuid4().hex[:12]}"
    share_code = f"fam_{secrets.token_urlsafe(8)}"
    member_id = f"fm_{uuid.uuid4().hex[:10]}"
    now_iso = _now_utc(clock).isoformat()

    clean_title = sanitize_nickname(title or "Family Dinner")
    clean_city = (city or host_user.get("city") or "Bengaluru").strip()
    clean_address = (address or host_user.get("address") or f"MG Road, {clean_city}").strip()[:200]
    clean_nick = sanitize_nickname(host_nickname or host_user.get("name") or "Host")
    sub_budget_paise = (
        rupees_to_paise(host_sub_budget_rupees)
        if host_sub_budget_rupees is not None
        else host_user.get("budget_paise")
    )

    conn.execute(
        """
        INSERT INTO family_tables (
            id, share_code, host_user_id, title, restaurant_id, city, address,
            version, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, NULL, ?, ?, 1, 'OPEN', ?, ?)
        """,
        (table_id, share_code, host_user["id"], clean_title, clean_city, clean_address, now_iso, now_iso),
    )
    conn.execute(
        """
        INSERT INTO family_members (
            id, table_id, nickname, diet, allergens_json, max_spice,
            sub_budget_paise, is_host, approved_version, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0, ?)
        """,
        (
            member_id,
            table_id,
            clean_nick,
            host_user["diet"],
            json.dumps(host_user.get("allergens", [])),
            host_max_spice,
            sub_budget_paise,
            now_iso,
        ),
    )
    return {"share_code": share_code, "table_id": table_id, "host_member_id": member_id}


def join_family_table(
    conn: sqlite3.Connection,
    *,
    share_code: str,
    nickname: str,
    diet: str = "veg",
    allergens: list[str] | None = None,
    max_spice: int = 5,
    sub_budget_rupees: float | None = None,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    table = _get_table_by_code(conn, share_code)
    if table["status"] != "OPEN":
        raise GuardrailViolation("FAMILY_TABLE_CLOSED", "This family table has already been ordered.", 409)
    if max_spice < 0 or max_spice > 5:
        raise GuardrailViolation("INVALID_SPICE", "max_spice must be between 0 and 5.")

    clean_diet = normalize_diet(diet)
    known_all, unknown_all = normalize_allergens(allergens)
    merged_all = known_all + [u for u in unknown_all if u not in known_all]
    clean_nick = sanitize_nickname(nickname)
    sub_budget_paise = rupees_to_paise(sub_budget_rupees) if sub_budget_rupees is not None else None
    if sub_budget_paise is not None and sub_budget_paise <= 0:
        raise GuardrailViolation("INVALID_BUDGET", "Sub-budget must be positive.")

    member_id = f"fm_{uuid.uuid4().hex[:10]}"
    now_iso = _now_utc(clock).isoformat()
    conn.execute(
        """
        INSERT INTO family_members (
            id, table_id, nickname, diet, allergens_json, max_spice,
            sub_budget_paise, is_host, approved_version, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
        """,
        (
            member_id,
            table["id"],
            clean_nick,
            clean_diet,
            json.dumps(merged_all),
            max_spice,
            sub_budget_paise,
            now_iso,
        ),
    )
    conn.execute(
        "UPDATE family_tables SET version = version + 1, updated_at = ? WHERE id = ?",
        (now_iso, table["id"]),
    )
    return {"member_id": member_id, "nickname": clean_nick, "diet": clean_diet, "allergens": merged_all}


def leave_family_table(
    conn: sqlite3.Connection,
    *,
    share_code: str,
    member_id: str,
    clock: Callable[[], datetime] | None = None,
) -> None:
    table = _get_table_by_code(conn, share_code)
    if table["status"] != "OPEN":
        raise GuardrailViolation("FAMILY_TABLE_CLOSED", "Cannot leave after order is placed.", 409)
    member = conn.execute(
        "SELECT * FROM family_members WHERE id = ? AND table_id = ?",
        (member_id.strip(), table["id"]),
    ).fetchone()
    if not member:
        raise GuardrailViolation("MEMBER_NOT_FOUND", "Family member not found.", 404)
    if member["is_host"]:
        raise GuardrailViolation("HOST_CANNOT_LEAVE", "Host cannot leave the family table.", 409)

    items = conn.execute("SELECT * FROM family_items WHERE table_id = ?", (table["id"],)).fetchall()
    for it in items:
        beneficiaries = json.loads(it["beneficiary_member_ids_json"])
        if member["id"] in beneficiaries:
            remaining = [b for b in beneficiaries if b != member["id"]]
            if not remaining:
                conn.execute("DELETE FROM family_items WHERE id = ?", (it["id"],))
            else:
                conn.execute(
                    "UPDATE family_items SET beneficiary_member_ids_json = ? WHERE id = ?",
                    (json.dumps(remaining), it["id"]),
                )
    conn.execute("DELETE FROM family_members WHERE id = ?", (member["id"],))

    rem_items = conn.execute("SELECT COUNT(*) FROM family_items WHERE table_id = ?", (table["id"],)).fetchone()[0]
    now_iso = _now_utc(clock).isoformat()
    conn.execute(
        "UPDATE family_tables SET restaurant_id = CASE WHEN ? = 0 THEN NULL ELSE restaurant_id END, "
        "version = version + 1, updated_at = ? WHERE id = ?",
        (rem_items, now_iso, table["id"]),
    )


def _check_dish_for_members(
    dish_row: sqlite3.Row,
    members: list[sqlite3.Row],
) -> list[dict[str, str]]:
    conflicts: list[dict[str, str]] = []
    dish_allergens = json.loads(dish_row["allergens_json"] or "[]")
    for m in members:
        m_allergens = json.loads(m["allergens_json"] or "[]")
        _, unknown = normalize_allergens(m_allergens)
        if unknown:
            conflicts.append(
                {
                    "member_id": m["id"],
                    "nickname": m["nickname"],
                    "reason": f"Untracked allergen(s) {', '.join(unknown)} cannot be verified",
                }
            )
            continue
        if not check_diet_compatibility(m["diet"], dish_row["veg_type"], bool(dish_row["jain_friendly"])):
            conflicts.append(
                {
                    "member_id": m["id"],
                    "nickname": m["nickname"],
                    "reason": f"Violates {m['nickname']}'s {m['diet']} diet",
                }
            )
        ok, matched, _ = check_allergen_safety(m_allergens, dish_allergens, dish_row["veg_type"])
        if not ok:
            conflicts.append(
                {
                    "member_id": m["id"],
                    "nickname": m["nickname"],
                    "reason": f"Contains {m['nickname']}'s allergen(s): {', '.join(matched)}",
                }
            )
        if int(dish_row["spice_level"]) > int(m["max_spice"]):
            conflicts.append(
                {
                    "member_id": m["id"],
                    "nickname": m["nickname"],
                    "reason": (
                        f"Spice level {dish_row['spice_level']} exceeds "
                        f"{m['nickname']}'s mild/max spice limit ({m['max_spice']})"
                    ),
                }
            )
    return conflicts


def add_family_item(
    conn: sqlite3.Connection,
    *,
    share_code: str,
    member_id: str,
    dish_id: str,
    quantity: int = 1,
    beneficiary_member_ids: list[str] | None = None,
    replace_restaurant: bool = False,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    if quantity < 1 or quantity > 30:
        raise GuardrailViolation("INVALID_QUANTITY", "Quantity must be between 1 and 30.")
    table = _get_table_by_code(conn, share_code)
    if table["status"] != "OPEN":
        raise GuardrailViolation("FAMILY_TABLE_CLOSED", "Cannot modify items after order is placed.", 409)

    actor = conn.execute(
        "SELECT * FROM family_members WHERE id = ? AND table_id = ?",
        (member_id.strip(), table["id"]),
    ).fetchone()
    if not actor:
        raise GuardrailViolation("MEMBER_NOT_FOUND", "Family member not found.", 404)

    target_ids = beneficiary_member_ids or [actor["id"]]
    all_members = conn.execute(
        "SELECT * FROM family_members WHERE table_id = ?", (table["id"],)
    ).fetchall()
    member_map = {m["id"]: m for m in all_members}
    beneficiaries: list[sqlite3.Row] = []
    for bid in target_ids:
        if bid not in member_map:
            raise GuardrailViolation("MEMBER_NOT_FOUND", f"Beneficiary '{bid}' is not in this family table.", 404)
        if member_map[bid] not in beneficiaries:
            beneficiaries.append(member_map[bid])

    clean_dish_id = dish_id.strip().upper()
    dish_row = conn.execute("SELECT * FROM dishes WHERE id = ?", (clean_dish_id,)).fetchone()
    if not dish_row:
        raise GuardrailViolation("DISH_NOT_FOUND", f"Dish '{dish_id}' does not exist.", 404)
    rest_row = conn.execute(
        "SELECT * FROM restaurants WHERE id = ?", (dish_row["restaurant_id"],)
    ).fetchone()
    if not rest_row:
        raise GuardrailViolation("RESTAURANT_NOT_FOUND", "Restaurant not found.", 404)

    is_open_now, closed_reason = is_restaurant_open_at(
        bool(rest_row["is_open"]), rest_row["open_hours"], clock=clock
    )
    if not is_open_now:
        raise GuardrailViolation("RESTAURANT_CLOSED", f"{rest_row['name']}: {closed_reason}", 409)

    conflicts = _check_dish_for_members(dish_row, beneficiaries)
    if conflicts:
        # Find up to 3 safe alternatives at the same restaurant for these beneficiaries
        rest_dishes = conn.execute(
            "SELECT * FROM dishes WHERE restaurant_id = ? ORDER BY rating DESC",
            (rest_row["id"],),
        ).fetchall()
        safe_alts = [
            {
                "id": rd["id"],
                "name": rd["name"],
                "price_rupees": round(int(rd["price_paise"]) / 100.0, 2),
                "spice_level": int(rd["spice_level"]),
                "jain_friendly": bool(rd["jain_friendly"]),
            }
            for rd in rest_dishes
            if not _check_dish_for_members(rd, beneficiaries)
        ][:3]
        details = "; ".join(f"{c['nickname']}: {c['reason']}" for c in conflicts)
        alt_msg = (
            f" Safe alternatives here: {', '.join(a['name'] + ' (' + a['id'] + ')' for a in safe_alts)}."
            if safe_alts
            else " No dishes at this restaurant satisfy all selected family members together."
        )
        raise GuardrailViolation(
            "FAMILY_CONFLICT",
            f"Conflict adding '{dish_row['name']}': {details}.{alt_msg}",
            409,
        )

    if table["restaurant_id"] and table["restaurant_id"] != rest_row["id"]:
        item_count = conn.execute(
            "SELECT COUNT(*) FROM family_items WHERE table_id = ?", (table["id"],)
        ).fetchone()[0]
        if item_count > 0 and not replace_restaurant:
            raise GuardrailViolation(
                "MULTIPLE_RESTAURANTS",
                f"Family table already has items from {table['restaurant_id']}. "
                "Set replace_restaurant=true to switch.",
                409,
            )
        conn.execute("DELETE FROM family_items WHERE table_id = ?", (table["id"],))

    now_iso = _now_utc(clock).isoformat()
    item_id = f"fi_{uuid.uuid4().hex[:10]}"
    conn.execute(
        """
        INSERT INTO family_items (
            id, table_id, dish_id, added_by_member_id, beneficiary_member_ids_json,
            quantity, unit_price_paise, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            item_id,
            table["id"],
            clean_dish_id,
            actor["id"],
            json.dumps([b["id"] for b in beneficiaries]),
            quantity,
            int(dish_row["price_paise"]),
            now_iso,
        ),
    )
    conn.execute(
        "UPDATE family_tables SET restaurant_id = ?, version = version + 1, updated_at = ? WHERE id = ?",
        (rest_row["id"], now_iso, table["id"]),
    )
    return {"item_id": item_id}


def remove_family_item(
    conn: sqlite3.Connection,
    *,
    share_code: str,
    item_id: str,
    clock: Callable[[], datetime] | None = None,
) -> None:
    table = _get_table_by_code(conn, share_code)
    if table["status"] != "OPEN":
        raise GuardrailViolation("FAMILY_TABLE_CLOSED", "Cannot remove items after order is placed.", 409)
    deleted = conn.execute(
        "DELETE FROM family_items WHERE id = ? AND table_id = ?",
        (item_id.strip(), table["id"]),
    ).rowcount
    if not deleted:
        raise GuardrailViolation("ITEM_NOT_FOUND", "Family item not found.", 404)
    rem = conn.execute("SELECT COUNT(*) FROM family_items WHERE table_id = ?", (table["id"],)).fetchone()[0]
    now_iso = _now_utc(clock).isoformat()
    conn.execute(
        "UPDATE family_tables SET restaurant_id = CASE WHEN ? = 0 THEN NULL ELSE restaurant_id END, "
        "version = version + 1, updated_at = ? WHERE id = ?",
        (rem, now_iso, table["id"]),
    )


def approve_family_table(
    conn: sqlite3.Connection,
    *,
    share_code: str,
    member_id: str,
) -> dict[str, Any]:
    table = _get_table_by_code(conn, share_code)
    if table["status"] != "OPEN":
        raise GuardrailViolation("FAMILY_TABLE_CLOSED", "Table is already ordered.", 409)
    updated = conn.execute(
        "UPDATE family_members SET approved_version = ? WHERE id = ? AND table_id = ?",
        (int(table["version"]), member_id.strip(), table["id"]),
    ).rowcount
    if not updated:
        raise GuardrailViolation("MEMBER_NOT_FOUND", "Family member not found.", 404)
    return {"approved_version": int(table["version"])}


def get_family_ledger(
    conn: sqlite3.Connection,
    *,
    share_code: str,
    settings: Settings,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    table = _get_table_by_code(conn, share_code)
    members = conn.execute(
        "SELECT * FROM family_members WHERE table_id = ? ORDER BY is_host DESC, created_at ASC",
        (table["id"],),
    ).fetchall()
    items = conn.execute(
        """
        SELECT fi.*, d.name AS dish_name, d.veg_type, d.jain_friendly, d.spice_level,
               d.allergens_json, d.price_paise AS live_price_paise, d.prep_minutes
        FROM family_items fi
        JOIN dishes d ON d.id = fi.dish_id
        WHERE fi.table_id = ?
        ORDER BY fi.created_at ASC
        """,
        (table["id"],),
    ).fetchall()

    rest_info = None
    max_prep = 0
    if table["restaurant_id"]:
        r = conn.execute("SELECT * FROM restaurants WHERE id = ?", (table["restaurant_id"],)).fetchone()
        if r:
            open_now, closed_reason = is_restaurant_open_at(bool(r["is_open"]), r["open_hours"], clock=clock)
            rest_info = {
                "id": r["id"],
                "name": r["name"],
                "city": r["city"],
                "cuisine": r["cuisine"],
                "summary": r["summary"],
                "open_hours": r["open_hours"],
                "currently_open": open_now,
                "closed_reason": closed_reason,
                "lat": float(r["lat"]),
                "lng": float(r["lng"]),
            }

    member_subtotals: dict[str, int] = {m["id"]: 0 for m in members}
    member_items_list: dict[str, list[dict[str, Any]]] = {m["id"]: [] for m in members}
    formatted_items: list[dict[str, Any]] = []
    subtotal_paise = 0

    for it in items:
        unit_p = int(it["live_price_paise"])
        qty = int(it["quantity"])
        line_total = unit_p * qty
        subtotal_paise += line_total
        max_prep = max(max_prep, int(it["prep_minutes"]))
        beneficiaries = [b for b in json.loads(it["beneficiary_member_ids_json"]) if b in member_subtotals]
        if not beneficiaries and members:
            beneficiaries = [members[0]["id"]]

        share_base, rem = divmod(line_total, len(beneficiaries))
        for idx, bid in enumerate(beneficiaries):
            share = share_base + (1 if idx < rem else 0)
            member_subtotals[bid] += share
            member_items_list[bid].append(
                {
                    "item_id": it["id"],
                    "dish_id": it["dish_id"],
                    "dish_name": it["dish_name"],
                    "quantity": qty,
                    "shared_with_count": len(beneficiaries),
                    "member_share_paise": share,
                    "member_share_rupees": round(share / 100.0, 2),
                }
            )

        formatted_items.append(
            {
                "id": it["id"],
                "dish_id": it["dish_id"],
                "dish_name": it["dish_name"],
                "veg_type": it["veg_type"],
                "jain_friendly": bool(it["jain_friendly"]),
                "spice_level": int(it["spice_level"]),
                "quantity": qty,
                "unit_price_paise": unit_p,
                "line_total_paise": line_total,
                "line_total_rupees": round(line_total / 100.0, 2),
                "added_by_member_id": it["added_by_member_id"],
                "beneficiary_member_ids": beneficiaries,
            }
        )

    gst_paise = (subtotal_paise * settings.gst_bps + 5_000) // 10_000 if subtotal_paise > 0 else 0
    delivery_fee_paise = settings.delivery_fee_paise if subtotal_paise > 0 else 0
    grand_total_paise = subtotal_paise + gst_paise + delivery_fee_paise

    # Allocate GST proportionally and delivery fee equally among active ordering members (or host)
    active_members = [m["id"] for m in members if member_subtotals[m["id"]] > 0]
    if not active_members and members:
        active_members = [members[0]["id"]]

    member_gst: dict[str, int] = {m["id"]: 0 for m in members}
    member_fee: dict[str, int] = {m["id"]: 0 for m in members}
    if subtotal_paise > 0 and active_members:
        allocated_gst = 0
        for mid in active_members:
            g = (gst_paise * member_subtotals[mid]) // subtotal_paise
            member_gst[mid] = g
            allocated_gst += g
        gst_rem = gst_paise - allocated_gst
        for idx, mid in enumerate(active_members):
            if idx < gst_rem:
                member_gst[mid] += 1

        fee_base, fee_rem = divmod(delivery_fee_paise, len(active_members))
        for idx, mid in enumerate(active_members):
            member_fee[mid] = fee_base + (1 if idx < fee_rem else 0)

    table_version = int(table["version"])
    ledger_members: list[dict[str, Any]] = []
    all_approved = len(members) > 0
    any_over_sub_budget = False
    for m in members:
        mid = m["id"]
        sub = member_subtotals[mid]
        gst_share = member_gst[mid]
        fee_share = member_fee[mid]
        total_share = sub + gst_share + fee_share
        sub_budget = m["sub_budget_paise"]
        over_budget = sub_budget is not None and total_share > int(sub_budget)
        if over_budget:
            any_over_sub_budget = True
        approved = int(m["approved_version"]) == table_version
        if not approved:
            all_approved = False
        ledger_members.append(
            {
                "id": mid,
                "nickname": m["nickname"],
                "diet": m["diet"],
                "allergens": json.loads(m["allergens_json"] or "[]"),
                "max_spice": int(m["max_spice"]),
                "is_host": bool(m["is_host"]),
                "approved": approved,
                "sub_budget_paise": sub_budget,
                "sub_budget_rupees": round(int(sub_budget) / 100.0, 2) if sub_budget is not None else None,
                "over_sub_budget": over_budget,
                "items": member_items_list[mid],
                "subtotal_paise": sub,
                "gst_paise": gst_share,
                "delivery_fee_paise": fee_share,
                "total_share_paise": total_share,
                "total_share_rupees": round(total_share / 100.0, 2),
                "total_share_display": format_paise(total_share),
            }
        )

    eta_minutes = None
    if rest_info and items:
        eta_minutes = compute_eta_minutes(
            max_prep, rest_info["lat"], rest_info["lng"], city=table["city"]
        )

    return {
        "table_id": table["id"],
        "share_code": table["share_code"],
        "title": table["title"],
        "city": table["city"],
        "address": table["address"],
        "version": table_version,
        "status": table["status"],
        "order_id": table["order_id"],
        "restaurant": rest_info,
        "items": formatted_items,
        "members": ledger_members,
        "all_approved": all_approved and len(formatted_items) > 0,
        "any_over_sub_budget": any_over_sub_budget,
        "requires_high_value_confirm": grand_total_paise > settings.high_value_threshold_paise,
        "subtotal_paise": subtotal_paise,
        "gst_paise": gst_paise,
        "delivery_fee_paise": delivery_fee_paise,
        "grand_total_paise": grand_total_paise,
        "grand_total_rupees": round(grand_total_paise / 100.0, 2),
        "grand_total_display": format_paise(grand_total_paise),
        "eta_minutes": eta_minutes,
    }


def place_family_order(
    conn: sqlite3.Connection,
    host_user: dict[str, Any],
    *,
    share_code: str,
    confirm_high_value: bool = False,
    settings: Settings,
    clock: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    table = _get_table_by_code(conn, share_code)
    if table["host_user_id"] != host_user["id"]:
        raise GuardrailViolation("HOST_ONLY", "Only the family table host can place the order.", 403)
    if table["status"] != "OPEN":
        raise GuardrailViolation("FAMILY_TABLE_CLOSED", "Family order has already been placed.", 409)

    ledger = get_family_ledger(conn, share_code=share_code, settings=settings, clock=clock)
    if not ledger["items"] or not ledger["restaurant"]:
        raise GuardrailViolation("EMPTY_CART", "Add at least one dish before placing the family order.", 400)
    if not ledger["restaurant"]["currently_open"]:
        raise GuardrailViolation(
            "RESTAURANT_CLOSED",
            f"{ledger['restaurant']['name']} is closed ({ledger['restaurant']['closed_reason']}).",
            409,
        )
    if not ledger["all_approved"]:
        unapproved = [m["nickname"] for m in ledger["members"] if not m["approved"]]
        raise GuardrailViolation(
            "FAMILY_APPROVAL_REQUIRED",
            f"Waiting on family approval for current cart from: {', '.join(unapproved)}.",
            409,
        )
    if ledger["requires_high_value_confirm"] and not confirm_high_value:
        raise GuardrailViolation(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            f"Family order total {ledger['grand_total_display']} exceeds ₹2,000. "
            "Explicit confirm_high_value=true is required.",
            409,
        )

    now = _now_utc(clock)
    now_iso = now.isoformat()
    order_id = f"ord_{uuid.uuid4().hex[:14]}"
    conf_id = f"famconf_{secrets.token_hex(10)}"

    # Create synthetic confirmation & order under host_user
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
            host_user["id"],
            ledger["restaurant"]["id"],
            conf_id,
            ledger["address"],
            ledger["city"],
            json.dumps(ledger["items"]),
            ledger["subtotal_paise"],
            ledger["gst_paise"],
            ledger["delivery_fee_paise"],
            ledger["grand_total_paise"],
            ledger["eta_minutes"] or 25,
            now_iso,
            now_iso,
        ),
    )
    conn.execute(
        "UPDATE family_tables SET status = 'PLACED', order_id = ?, updated_at = ? WHERE id = ?",
        (order_id, now_iso, table["id"]),
    )
    row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    return {
        "order": _order_row_to_dict(conn, row, now),
        "ledger": get_family_ledger(conn, share_code=share_code, settings=settings, clock=clock),
    }
