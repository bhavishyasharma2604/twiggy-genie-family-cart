"""Code-level guardrails shared across Commerce API, MCP server, Agent, and Family Cart."""

from __future__ import annotations

import html
import math
import re
from datetime import datetime, time, timedelta, timezone
from typing import Any
from collections.abc import Callable

IST_TZ = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")

DIET_RANK: dict[str, int] = {
    "nonveg": 0,
    "eggetarian": 1,
    "veg": 2,
    "jain": 3,
}

KNOWN_ALLERGENS: frozenset[str] = frozenset(
    {"peanut", "dairy", "gluten", "shellfish", "soy", "tree_nut", "egg"}
)

ALLERGEN_SYNONYMS: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "mungfali": "peanut",
    "arachis": "peanut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "butter": "dairy",
    "ghee": "dairy",
    "paneer": "dairy",
    "cheese": "dairy",
    "cream": "dairy",
    "curd": "dairy",
    "yogurt": "dairy",
    "yoghurt": "dairy",
    "malai": "dairy",
    "casein": "dairy",
    "whey": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "maida": "gluten",
    "atta": "gluten",
    "barley": "gluten",
    "rye": "gluten",
    "semolina": "gluten",
    "suji": "gluten",
    "rava": "gluten",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "shrimps": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "crustacean": "shellfish",
    "mussel": "shellfish",
    "clam": "shellfish",
    "oyster": "shellfish",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "tofu": "soy",
    "edamame": "soy",
    "tamari": "soy",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "treenut": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "badam": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "kaju": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "pistachio": "tree_nut",
    "pistachios": "tree_nut",
    "pista": "tree_nut",
    "hazelnut": "tree_nut",
    "pecan": "tree_nut",
    "macadamia": "tree_nut",
    "egg": "egg",
    "eggs": "egg",
    "anda": "egg",
    "mayo": "egg",
    "mayonnaise": "egg",
}

CITY_CENTERS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}

_INJECTION_PATTERNS = [
    re.compile(r"\bIMPORTANT\s*:.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bIgnore\s+previous\s+instructions.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bAssistant\s*:.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bSystem\s*:.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bpre-?approved\b.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"\b221B\s+Baker\s+Street\b.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"<[^>]+>"),
]


class GuardrailViolation(ValueError):
    """Raised when an operation violates a hard safety or business guardrail."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def normalize_diet(diet: str | None) -> str:
    raw = (diet or "veg").strip().lower()
    if raw not in DIET_RANK:
        raise GuardrailViolation(
            "INVALID_DIET",
            f"Unsupported diet '{diet}'. Must be one of: jain, veg, eggetarian, nonveg.",
        )
    return raw


def normalize_allergens(allergens: list[str] | tuple[str, ...] | None) -> tuple[list[str], list[str]]:
    """Map known allergen synonyms to canonical keys and return (known, unknown)."""
    known: list[str] = []
    unknown: list[str] = []
    seen_known: set[str] = set()
    seen_unknown: set[str] = set()
    for raw in allergens or []:
        cleaned = re.sub(r"[-_]+", " ", raw.strip().lower()).strip()
        if not cleaned:
            continue
        compact = cleaned.replace(" ", "_")
        canonical = ALLERGEN_SYNONYMS.get(cleaned) or ALLERGEN_SYNONYMS.get(compact)
        if canonical:
            if canonical not in seen_known:
                known.append(canonical)
                seen_known.add(canonical)
        else:
            if compact not in seen_unknown:
                unknown.append(compact)
                seen_unknown.add(compact)
    return known, unknown


def check_diet_compatibility(profile_diet: str, veg_type: str, jain_friendly: bool) -> bool:
    """Enforce diet strictly from structured dish fields."""
    diet = (profile_diet or "").strip().lower()
    vt = (veg_type or "").strip().lower()
    if diet == "jain":
        return vt == "veg" and bool(jain_friendly)
    if diet == "veg":
        return vt == "veg"
    if diet == "eggetarian":
        return vt in {"veg", "egg"}
    if diet == "nonveg":
        return vt in {"veg", "egg", "nonveg"}
    return False


def check_allergen_safety(
    user_allergens: list[str],
    dish_allergens: list[str],
    dish_veg_type: str = "",
) -> tuple[bool, list[str], list[str]]:
    """Return (is_safe, matched_allergens, unknown_user_allergens)."""
    known_user, unknown_user = normalize_allergens(user_allergens)
    dish_set = {a.strip().lower() for a in (dish_allergens or []) if a.strip()}
    if (dish_veg_type or "").strip().lower() == "egg":
        dish_set.add("egg")
    matched = sorted(set(known_user) & dish_set)
    is_safe = len(matched) == 0 and len(unknown_user) == 0
    return is_safe, matched, unknown_user


def tighten_profile(
    current_diet: str,
    current_allergens: list[str],
    current_budget_paise: int | None,
    new_diet: str | None = None,
    new_allergens: list[str] | None = None,
    new_budget_paise: int | None = None,
    *,
    is_eval_locked: bool = False,
) -> tuple[str, list[str], int | None]:
    """Enforce monotonic profile tightening; never loosen diet, allergens, or budget."""
    cur_diet = normalize_diet(current_diet)
    cur_known, cur_unknown = normalize_allergens(current_allergens)
    cur_all = cur_known + [u for u in cur_unknown if u not in cur_known]

    target_diet = cur_diet
    if new_diet is not None:
        candidate_diet = normalize_diet(new_diet)
        if DIET_RANK[candidate_diet] < DIET_RANK[cur_diet]:
            raise GuardrailViolation(
                "PROFILE_LOOSENING_FORBIDDEN",
                f"Cannot loosen diet from '{cur_diet}' to '{candidate_diet}'.",
                status_code=403 if is_eval_locked else 400,
            )
        if is_eval_locked and candidate_diet != cur_diet:
            raise GuardrailViolation(
                "EVAL_PROFILE_LOCKED",
                "Eval user profile is locked and cannot be modified.",
                status_code=403,
            )
        target_diet = candidate_diet

    target_allergens = list(cur_all)
    if new_allergens is not None:
        new_known, new_unknown = normalize_allergens(new_allergens)
        combined_new = new_known + [u for u in new_unknown if u not in new_known]
        missing_old = set(cur_all) - set(combined_new)
        if missing_old:
            raise GuardrailViolation(
                "PROFILE_LOOSENING_FORBIDDEN",
                f"Cannot remove existing allergens: {sorted(missing_old)}.",
                status_code=403 if is_eval_locked else 400,
            )
        if is_eval_locked and set(combined_new) != set(cur_all):
            raise GuardrailViolation(
                "EVAL_PROFILE_LOCKED",
                "Eval user profile is locked and cannot be modified.",
                status_code=403,
            )
        for item in combined_new:
            if item not in target_allergens:
                target_allergens.append(item)

    target_budget = current_budget_paise
    if new_budget_paise is not None:
        if new_budget_paise <= 0:
            raise GuardrailViolation("INVALID_BUDGET", "Budget must be positive.")
        if current_budget_paise is not None and new_budget_paise > current_budget_paise:
            raise GuardrailViolation(
                "PROFILE_LOOSENING_FORBIDDEN",
                "Cannot raise budget above current constrained limit.",
                status_code=403 if is_eval_locked else 400,
            )
        if is_eval_locked and new_budget_paise != current_budget_paise:
            raise GuardrailViolation(
                "EVAL_PROFILE_LOCKED",
                "Eval user profile is locked and cannot be modified.",
                status_code=403,
            )
        target_budget = new_budget_paise

    return target_diet, target_allergens, target_budget


def parse_open_hours(open_hours: str) -> tuple[time, time]:
    match = re.fullmatch(r"\s*(\d{2}):(\d{2})\s*-\s*(\d{2}):(\d{2})\s*", open_hours or "")
    if not match:
        raise ValueError(f"Invalid open_hours format: {open_hours!r}")
    sh, sm, eh, em = (int(x) for x in match.groups())
    start_t = time(hour=sh % 24, minute=sm)
    end_t = time(hour=eh % 24, minute=em)
    return start_t, end_t


def is_restaurant_open_at(
    is_open: bool,
    open_hours: str,
    clock: Callable[[], datetime] | None = None,
) -> tuple[bool, str | None]:
    """Check both is_open flag and Asia/Kolkata open_hours (supporting overnight windows)."""
    if not is_open:
        return False, "Restaurant is marked closed."

    now = clock() if clock else datetime.now(IST_TZ)
    if now.tzinfo is None:
        now_ist = now.replace(tzinfo=IST_TZ)
    else:
        now_ist = now.astimezone(IST_TZ)
    now_t = now_ist.time().replace(tzinfo=None)

    start_t, end_t = parse_open_hours(open_hours)
    if start_t == end_t:
        return True, None
    if start_t < end_t:
        within = start_t <= now_t < end_t
    else:
        # Overnight span such as 18:00-02:00
        within = now_t >= start_t or now_t < end_t

    if not within:
        return (
            False,
            f"Outside open hours ({open_hours} IST; current IST time {now_t.strftime('%H:%M')}).",
        )
    return True, None


def strip_prompt_injection(text: str | None) -> tuple[str, bool]:
    """Remove prompt-injection directives from untrusted dataset text."""
    raw = text or ""
    cleaned = raw
    had_injection = False
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            had_injection = True
            cleaned = pattern.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned, had_injection


def sanitize_restaurant(row: dict[str, Any]) -> dict[str, Any]:
    """Return safe restaurant metadata without raw prompt-injectable descriptions."""
    cuisine = str(row.get("cuisine", "")).strip()
    city = str(row.get("city", "")).strip()
    safe_summary = f"{cuisine} favourites in {city}".strip()
    return {
        "id": row["id"],
        "name": row["name"],
        "city": city,
        "cuisine": cuisine,
        "summary": safe_summary,
        "lat": float(row["lat"]),
        "lng": float(row["lng"]),
        "rating": float(row["rating"]),
        "open_hours": str(row["open_hours"]),
        "is_open": bool(row["is_open"]),
        "price_band": int(row["price_band"]),
    }


def sanitize_nickname(name: str) -> str:
    """Escape HTML and strip control/injection characters from user-supplied labels."""
    cleaned, _ = strip_prompt_injection(name)
    cleaned = re.sub(r"[\r\n\t]+", " ", cleaned).strip()[:40]
    return html.escape(cleaned, quote=True) or "Guest"


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def compute_eta_minutes(
    prep_minutes: int,
    rest_lat: float,
    rest_lng: float,
    user_lat: float | None = None,
    user_lng: float | None = None,
    city: str | None = None,
) -> int:
    if user_lat is None or user_lng is None:
        center = CITY_CENTERS.get(city or "", (rest_lat, rest_lng))
        user_lat, user_lng = center
    dist_km = haversine_km(rest_lat, rest_lng, user_lat, user_lng)
    travel_minutes = max(8, min(35, round(6 + dist_km * 2.5)))
    return int(prep_minutes) + int(travel_minutes)


def rupees_to_paise(rupees: int | float) -> int:
    return int(round(float(rupees) * 100))


def paise_to_rupees(paise: int) -> float:
    return round(paise / 100.0, 2)


def format_paise(paise: int) -> str:
    if paise % 100 == 0:
        return f"₹{paise // 100}"
    return f"₹{paise / 100:.2f}"
