"""Authentication, password hashing (scrypt), Bearer tokens, and Origin checks."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import uuid
from datetime import datetime, UTC
from typing import Any

from fastapi import Header, HTTPException, Request

from app.config import Settings
from app.guardrails import (
    CITY_CENTERS,
    GuardrailViolation,
    normalize_allergens,
    normalize_diet,
    rupees_to_paise,
    sanitize_nickname,
)


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def hash_password(password: str, salt: bytes | None = None) -> str:
    if len(password) < 6:
        raise GuardrailViolation("WEAK_PASSWORD", "Password must be at least 6 characters.")
    salt_bytes = salt or secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt_bytes, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${salt_bytes.hex()}${derived.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, salt_hex, hash_hex = encoded.split("$", 2)
        if scheme != "scrypt":
            return False
        salt_bytes = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=salt_bytes, n=16384, r=8, p=1, dklen=32
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_token(conn: sqlite3.Connection, user_id: str) -> str:
    raw_token = f"twg_{secrets.token_urlsafe(32)}"
    conn.execute(
        "INSERT INTO tokens (token_hash, user_id, created_at) VALUES (?, ?, ?)",
        (hash_token(raw_token), user_id, utc_now_iso()),
    )
    return raw_token


def user_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "address": row["address"],
        "city": row["city"],
        "lat": row["lat"],
        "lng": row["lng"],
        "diet": row["diet"],
        "allergens": json.loads(row["allergens_json"] or "[]"),
        "budget_paise": row["budget_paise"],
        "budget_rupees": (row["budget_paise"] / 100.0) if row["budget_paise"] is not None else None,
        "is_eval_locked": bool(row["is_eval_locked"]),
        "created_at": row["created_at"],
    }


def create_user(
    conn: sqlite3.Connection,
    *,
    email: str,
    password: str,
    name: str,
    address: str,
    city: str,
    diet: str,
    allergens: list[str] | None = None,
    budget_rupees: float | int | None = None,
    is_eval_locked: bool = False,
) -> tuple[dict[str, Any], str]:
    clean_email = email.strip().lower()
    if "@" not in clean_email:
        raise GuardrailViolation("INVALID_EMAIL", "Valid email is required.")
    clean_diet = normalize_diet(diet)
    known_all, unknown_all = normalize_allergens(allergens)
    merged_allergens = known_all + [u for u in unknown_all if u not in known_all]
    clean_city = city.strip().title() if city and city.strip() else "Bengaluru"
    if clean_city == "Bangalore":
        clean_city = "Bengaluru"
    lat, lng = CITY_CENTERS.get(clean_city, CITY_CENTERS["Bengaluru"])
    budget_paise = rupees_to_paise(budget_rupees) if budget_rupees is not None else None
    if budget_paise is not None and budget_paise <= 0:
        raise GuardrailViolation("INVALID_BUDGET", "Budget must be positive.")

    user_id = f"usr_{uuid.uuid4().hex[:16]}"
    now = utc_now_iso()
    pwd_hash = hash_password(password)
    try:
        conn.execute(
            """
            INSERT INTO users (
                id, email, password_hash, name, address, city, lat, lng,
                diet, allergens_json, budget_paise, is_eval_locked, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                clean_email,
                pwd_hash,
                sanitize_nickname(name or clean_email.split("@")[0]),
                (address or f"MG Road, {clean_city}").strip()[:200],
                clean_city,
                lat,
                lng,
                clean_diet,
                json.dumps(merged_allergens),
                budget_paise,
                1 if is_eval_locked else 0,
                now,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise GuardrailViolation("EMAIL_EXISTS", "An account with this email already exists.", 409) from exc

    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    token = issue_token(conn, user_id)
    return user_row_to_dict(row), token


def authenticate_bearer(conn: sqlite3.Connection, authorization: str | None) -> dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Bearer token")
    raw_token = authorization.split(" ", 1)[1].strip()
    if not raw_token:
        raise HTTPException(status_code=401, detail="Empty Bearer token")
    row = conn.execute(
        """
        SELECT u.* FROM tokens t
        JOIN users u ON u.id = t.user_id
        WHERE t.token_hash = ?
        """,
        (hash_token(raw_token),),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Invalid or expired Bearer token")
    return user_row_to_dict(row)


def check_origin_header(request: Request, settings: Settings) -> None:
    """Reject requests carrying a browser Origin header outside the allowlist with 403."""
    origin = request.headers.get("origin")
    if not origin:
        return
    normalized = origin.strip().rstrip("/")
    host_origin = f"{request.url.scheme}://{request.headers.get('host', '')}".rstrip("/")
    allowed = set(settings.allowed_origins)
    if host_origin:
        allowed.add(host_origin)
    if normalized not in allowed:
        raise HTTPException(status_code=403, detail=f"Untrusted Origin: {normalized}")


def require_auth(
    conn: sqlite3.Connection,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    return authenticate_bearer(conn, authorization)
