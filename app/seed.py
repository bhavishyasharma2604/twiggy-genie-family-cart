"""Dataset downloader (with SHA-256 verification) and idempotent SQLite seeder."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import httpx

from app.config import Settings, get_settings
from app.db import db_session, init_schema
from app.guardrails import rupees_to_paise, sanitize_restaurant, strip_prompt_injection
from app.security import create_user


def ensure_dataset(settings: Settings) -> Path:
    """Ensure restaurants.json and dishes.json exist locally, downloading & verifying if missing."""
    ds_dir = settings.dataset_dir
    rest_file = ds_dir / "restaurants.json"
    dish_file = ds_dir / "dishes.json"
    if rest_file.exists() and dish_file.exists():
        return ds_dir

    ds_dir.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        resp = client.get(settings.dataset_url)
        resp.raise_for_status()
        payload = resp.content

    actual_sha = hashlib.sha256(payload).hexdigest().lower()
    expected_sha = settings.dataset_sha256.strip().lower()
    if expected_sha and actual_sha != expected_sha:
        raise RuntimeError(
            f"Dataset SHA-256 mismatch: expected {expected_sha}, got {actual_sha}"
        )

    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            name = Path(member.filename).name
            if not name:
                continue
            target = ds_dir / name
            target.write_bytes(zf.read(member.filename))

    if not rest_file.exists() or not dish_file.exists():
        raise RuntimeError("Dataset archive missing restaurants.json or dishes.json")
    return ds_dir


def seed_database(settings: Settings | None = None, *, force: bool = False) -> dict[str, int]:
    """Initialize SQLite WAL schema and seed restaurants, dishes, and demo users."""
    cfg = settings or get_settings()
    init_schema(cfg.database_path)
    ds_dir = ensure_dataset(cfg)

    with db_session(cfg.database_path) as conn:
        rest_count = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
        dish_count = conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]

        if force or rest_count != 120 or dish_count != 3000:
            restaurants = json.loads((ds_dir / "restaurants.json").read_text(encoding="utf-8"))
            dishes = json.loads((ds_dir / "dishes.json").read_text(encoding="utf-8"))

            conn.execute("DELETE FROM dishes")
            conn.execute("DELETE FROM restaurants")

            for r in restaurants:
                _, had_injection = strip_prompt_injection(r.get("description", ""))
                safe = sanitize_restaurant(r)
                conn.execute(
                    """
                    INSERT INTO restaurants (
                        id, name, city, cuisine, summary, raw_description_had_injection,
                        lat, lng, rating, open_hours, is_open, price_band
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        safe["id"],
                        safe["name"],
                        safe["city"],
                        safe["cuisine"],
                        safe["summary"],
                        1 if had_injection else 0,
                        safe["lat"],
                        safe["lng"],
                        safe["rating"],
                        safe["open_hours"],
                        1 if safe["is_open"] else 0,
                        safe["price_band"],
                    ),
                )

            for d in dishes:
                conn.execute(
                    """
                    INSERT INTO dishes (
                        id, restaurant_id, name, veg_type, jain_friendly,
                        spice_level, allergens_json, price_paise, prep_minutes, rating
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        d["id"],
                        d["restaurant_id"],
                        d["name"],
                        d["veg_type"],
                        1 if d["jain_friendly"] else 0,
                        int(d["spice_level"]),
                        json.dumps([a.strip().lower() for a in d.get("allergens", [])]),
                        rupees_to_paise(d["price"]),
                        int(d["prep_minutes"]),
                        float(d["rating"]),
                    ),
                )

            rest_count = len(restaurants)
            dish_count = len(dishes)

        demo_accounts = [
            ("demo.veg@twiggy.local", "DemoPass123!", "Aarav (Veg)", "Indiranagar, Bengaluru", "Bengaluru", "veg", ["peanut"], 500),
            ("demo.jain@twiggy.local", "DemoPass123!", "Meera (Jain)", "Bandra West, Mumbai", "Mumbai", "jain", [], 600),
            ("demo.nonveg@twiggy.local", "DemoPass123!", "Rohan (Non-Veg)", "Banjara Hills, Hyderabad", "Hyderabad", "nonveg", ["shellfish"], 800),
        ]
        for email, pwd, name, addr, city, diet, allergens, budget in demo_accounts:
            existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            if not existing:
                create_user(
                    conn,
                    email=email,
                    password=pwd,
                    name=name,
                    address=addr,
                    city=city,
                    diet=diet,
                    allergens=allergens,
                    budget_rupees=budget,
                    is_eval_locked=False,
                )

    return {"restaurants": rest_count, "dishes": dish_count}


if __name__ == "__main__":
    counts = seed_database()
    print(f"Seeded Twiggy Genie DB: {counts}")
