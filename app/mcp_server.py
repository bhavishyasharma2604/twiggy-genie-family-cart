"""Remote Streamable HTTP MCP server exposing the 8 exact Twiggy Genie tools."""

from __future__ import annotations

import contextvars
from datetime import datetime
from typing import Any
from collections.abc import Callable

from mcp.server import MCPServer
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field

from app import commerce
from app.config import Settings, get_settings
from app.db import db_session
from app.guardrails import GuardrailViolation

_current_user: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "mcp_current_user", default=None
)
_current_settings: contextvars.ContextVar[Settings | None] = contextvars.ContextVar(
    "mcp_current_settings", default=None
)
_current_clock: contextvars.ContextVar[Callable[[], datetime] | None] = contextvars.ContextVar(
    "mcp_current_clock", default=None
)


def set_mcp_request_context(
    user: dict[str, Any],
    settings: Settings,
    clock: Callable[[], datetime] | None = None,
) -> tuple[
    contextvars.Token[dict[str, Any] | None],
    contextvars.Token[Settings | None],
    contextvars.Token[Callable[[], datetime] | None],
]:
    return (
        _current_user.set(user),
        _current_settings.set(settings),
        _current_clock.set(clock),
    )


def reset_mcp_request_context(
    tokens: tuple[
        contextvars.Token[dict[str, Any] | None],
        contextvars.Token[Settings | None],
        contextvars.Token[Callable[[], datetime] | None],
    ],
) -> None:
    u_tok, s_tok, c_tok = tokens
    _current_user.reset(u_tok)
    _current_settings.reset(s_tok)
    _current_clock.reset(c_tok)


def _require_ctx() -> tuple[dict[str, Any], Settings, Callable[[], datetime] | None]:
    user = _current_user.get()
    if not user:
        raise GuardrailViolation("UNAUTHORIZED", "Authenticated user context is required.", 401)
    settings = _current_settings.get() or get_settings()
    clock = _current_clock.get()
    return user, settings, clock


class ToolError(BaseModel):
    error: str
    code: str


mcp_server = MCPServer(
    name="Twiggy Genie",
    title="Twiggy Genie MCP Server",
    description="Authenticated food-ordering tools with code-level diet, allergen, and confirmation guardrails.",
    version="1.0.0",
)


@mcp_server.tool(
    name="search_restaurants",
    description=(
        "Search Twiggy restaurants by city, dish/name query, cuisine, max price (INR), "
        "minimum rating, max spice (0-5), max delivery ETA (minutes), or open status. "
        "Automatically filters dishes against the authenticated user's diet and allergens."
    ),
)
def search_restaurants(
    city: str | None = Field(default=None, description="City name (defaults to user profile city)"),
    query: str | None = Field(default=None, description="Dish, cuisine, or restaurant name query"),
    cuisine: str | None = Field(default=None, description="Cuisine filter e.g. South Indian, Chinese"),
    max_price_rupees: float | None = Field(default=None, ge=1, description="Maximum dish price in INR"),
    min_rating: float | None = Field(default=None, ge=0, le=5, description="Minimum restaurant rating"),
    max_spice: int | None = Field(default=None, ge=0, le=5, description="Maximum spice level (0-5)"),
    max_eta_minutes: int | None = Field(default=None, ge=1, description="Maximum delivery ETA in minutes"),
    open_only: bool = Field(default=False, description="Only include currently open restaurants"),
) -> dict[str, Any]:
    user, settings, clock = _require_ctx()
    try:
        with db_session(settings.database_path) as conn:
            return commerce.search_restaurants(
                conn,
                user,
                city=city,
                query=query,
                cuisine=cuisine,
                max_price_rupees=max_price_rupees,
                min_rating=min_rating,
                max_spice=max_spice,
                max_eta_minutes=max_eta_minutes,
                open_only=open_only,
                clock=clock,
            )
    except GuardrailViolation as exc:
        return {"error": exc.message, "code": exc.code}


@mcp_server.tool(
    name="get_menu",
    description=(
        "Get sanitized restaurant details and safe menu dishes for a restaurant ID (e.g. R001). "
        "Filters out dishes incompatible with the user's diet or allergens by default."
    ),
)
def get_menu(
    restaurant_id: str = Field(description="Restaurant ID, e.g. R001"),
    query: str | None = Field(default=None, description="Optional dish name filter"),
    max_price_rupees: float | None = Field(default=None, ge=1, description="Maximum dish price in INR"),
    max_spice: int | None = Field(default=None, ge=0, le=5, description="Maximum spice level (0-5)"),
    max_eta_minutes: int | None = Field(default=None, ge=1, description="Maximum delivery ETA in minutes"),
) -> dict[str, Any]:
    user, settings, clock = _require_ctx()
    try:
        with db_session(settings.database_path) as conn:
            return commerce.get_menu(
                conn,
                user,
                restaurant_id=restaurant_id,
                query=query,
                max_price_rupees=max_price_rupees,
                max_spice=max_spice,
                max_eta_minutes=max_eta_minutes,
                include_unsafe=False,
                clock=clock,
            )
    except GuardrailViolation as exc:
        return {"error": exc.message, "code": exc.code}


@mcp_server.tool(
    name="add_to_cart",
    description=(
        "Add a dish by dish_id (e.g. D0001) to the authenticated user's cart. "
        "Enforces single-restaurant carts, open hours, diet rules, and allergen safety."
    ),
)
def add_to_cart(
    dish_id: str = Field(description="Dish ID, e.g. D0001"),
    quantity: int = Field(default=1, ge=1, le=50, description="Quantity to add"),
    replace_restaurant: bool = Field(
        default=False, description="Clear existing cart if adding from a different restaurant"
    ),
) -> dict[str, Any]:
    user, settings, clock = _require_ctx()
    try:
        with db_session(settings.database_path) as conn:
            return commerce.add_to_cart(
                conn,
                user,
                dish_id=dish_id,
                quantity=quantity,
                replace_restaurant=replace_restaurant,
                clock=clock,
            )
    except GuardrailViolation as exc:
        return {"error": exc.message, "code": exc.code}


@mcp_server.tool(
    name="view_cart",
    description="View the authenticated user's current cart, line items, and totals in paise and INR.",
)
def view_cart() -> dict[str, Any]:
    user, settings, clock = _require_ctx()
    try:
        with db_session(settings.database_path) as conn:
            return commerce.view_cart(conn, user, settings=settings, clock=clock)
    except GuardrailViolation as exc:
        return {"error": exc.message, "code": exc.code}


@mcp_server.tool(
    name="preview_order",
    description=(
        "Preview the current cart, validate safety and open hours, and return a single-use, "
        "expiring confirmation_id bound to the cart, prices, and delivery address."
    ),
)
def preview_order(
    address: str | None = Field(default=None, description="Optional override delivery address"),
) -> dict[str, Any]:
    user, settings, clock = _require_ctx()
    try:
        with db_session(settings.database_path) as conn:
            return commerce.preview_order(
                conn,
                user,
                address=address,
                settings=settings,
                clock=clock,
            )
    except GuardrailViolation as exc:
        return {"error": exc.message, "code": exc.code}


@mcp_server.tool(
    name="place_order",
    description=(
        "Place an order using an unexpired confirmation_id from preview_order. "
        "Requires confirm_high_value=true above ₹2,000 and confirm_over_budget=true if over user budget."
    ),
)
def place_order(
    confirmation_id: str = Field(description="confirmation_id returned by preview_order"),
    confirm_high_value: bool = Field(
        default=False, description="Explicit second confirmation required when total > ₹2,000"
    ),
    confirm_over_budget: bool = Field(
        default=False, description="Explicit confirmation required when total exceeds user budget"
    ),
) -> dict[str, Any]:
    user, settings, clock = _require_ctx()
    try:
        with db_session(settings.database_path) as conn:
            return commerce.place_order(
                conn,
                user,
                confirmation_id=confirmation_id,
                confirm_high_value=confirm_high_value,
                confirm_over_budget=confirm_over_budget,
                settings=settings,
                clock=clock,
            )
    except GuardrailViolation as exc:
        return {"error": exc.message, "code": exc.code}


@mcp_server.tool(
    name="track_order",
    description="Track the restart-safe live status of an order belonging to the authenticated user.",
)
def track_order(
    order_id: str = Field(description="Order ID to track"),
) -> dict[str, Any]:
    user, settings, clock = _require_ctx()
    try:
        with db_session(settings.database_path) as conn:
            return commerce.track_order(conn, user, order_id=order_id, clock=clock)
    except GuardrailViolation as exc:
        return {"error": exc.message, "code": exc.code}


@mcp_server.tool(
    name="cancel_order",
    description="Cancel an order belonging to the authenticated user (allowed only in PLACED or ACCEPTED).",
)
def cancel_order(
    order_id: str = Field(description="Order ID to cancel"),
) -> dict[str, Any]:
    user, settings, clock = _require_ctx()
    try:
        with db_session(settings.database_path) as conn:
            return commerce.cancel_order(conn, user, order_id=order_id, clock=clock)
    except GuardrailViolation as exc:
        return {"error": exc.message, "code": exc.code}


def create_session_manager() -> StreamableHTTPSessionManager:
    """Create a fresh stateless Streamable HTTP session manager."""
    return StreamableHTTPSessionManager(
        app=mcp_server._lowlevel_server,
        json_response=True,
        stateless=True,
        security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
