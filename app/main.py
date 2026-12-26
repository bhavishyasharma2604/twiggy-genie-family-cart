"""FastAPI application, REST endpoints, SSE streaming, and Streamable HTTP /mcp gateway."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from collections.abc import AsyncIterator

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import commerce, family_cart
from app.agent import run_agent_turn, stream_agent_events
from app.config import Settings, get_settings
from app.db import db_session
from app.guardrails import (
    CITY_CENTERS,
    GuardrailViolation,
    rupees_to_paise,
    sanitize_nickname,
    tighten_profile,
)
from app.mcp_server import (
    create_session_manager,
    reset_mcp_request_context,
    set_mcp_request_context,
)
from app.security import (
    authenticate_bearer,
    check_origin_header,
    create_user,
    issue_token,
    user_row_to_dict,
    verify_password,
)
from app.seed import seed_database

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


class MCPGatewayMiddleware:
    """Pure ASGI middleware serving /mcp and /mcp/ without 307 redirects."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("path") not in {"/mcp", "/mcp/"}:
            await self.app(scope, receive, send)
            return

        fastapi_app: FastAPI = scope["app"]
        settings: Settings = fastapi_app.state.settings
        headers_dict = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope.get("headers", [])
        }
        origin = headers_dict.get("origin")
        scheme = scope.get("scheme", "http")
        host = headers_dict.get("host", "")
        allowed_origins = set(settings.allowed_origins)
        if host:
            allowed_origins.add(f"{scheme}://{host}".rstrip("/"))

        if origin:
            norm_origin = origin.strip().rstrip("/")
            if norm_origin not in allowed_origins:
                resp = JSONResponse({"detail": f"Untrusted Origin: {norm_origin}"}, status_code=403)
                await resp(scope, receive, send)
                return

        cors_headers: list[tuple[bytes, bytes]] = []
        if origin:
            cors_headers = [
                (b"access-control-allow-origin", origin.strip().rstrip("/").encode("latin-1")),
                (b"access-control-allow-methods", b"GET, POST, DELETE, OPTIONS"),
                (
                    b"access-control-allow-headers",
                    b"Authorization, Content-Type, Accept, Mcp-Session-Id, Last-Event-ID",
                ),
                (b"access-control-expose-headers", b"Mcp-Session-Id"),
                (b"vary", b"Origin"),
            ]

        if scope.get("method") == "OPTIONS":
            await send(
                {
                    "type": "http.response.start",
                    "status": 204,
                    "headers": cors_headers,
                }
            )
            await send({"type": "http.response.body", "body": b""})
            return

        try:
            with db_session(settings.database_path) as conn:
                user = authenticate_bearer(conn, headers_dict.get("authorization"))
        except HTTPException as exc:
            resp = JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
            await resp(scope, receive, send)
            return

        async def send_with_cors(message: Message) -> None:
            if message["type"] == "http.response.start" and cors_headers:
                existing = list(message.get("headers", []))
                existing_names = {k.lower() for k, _ in existing}
                for k, v in cors_headers:
                    if k.lower() not in existing_names:
                        existing.append((k, v))
                message = {**message, "headers": existing}
            await send(message)

        tokens = set_mcp_request_context(user, settings)
        try:
            session_manager = fastapi_app.state.session_manager
            await session_manager.handle_request(scope, receive, send_with_cors)
        finally:
            reset_mcp_request_context(tokens)


# --- Pydantic Schemas ---


class SignupRequest(BaseModel):
    email: str
    password: str = Field(min_length=6)
    name: str = "User"
    address: str = "MG Road"
    city: str = "Bengaluru"
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    budget: float | None = Field(default=None, gt=0)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    address: str | None = None
    city: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    budget: float | None = Field(default=None, gt=0)


class EvalTokenRequest(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: float | None = Field(default=500, gt=0)
    address: str | None = None


class AddCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)
    replace_restaurant: bool = False


class PreviewOrderRequest(BaseModel):
    address: str | None = None


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False
    confirm_over_budget: bool = False


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None
    confirm_high_value: bool = False
    confirm_over_budget: bool = False


class FamilyCreateRequest(BaseModel):
    title: str = "Sunday Family Dinner"
    city: str | None = None
    address: str | None = None
    host_nickname: str | None = None
    host_max_spice: int = Field(default=5, ge=0, le=5)
    host_sub_budget_rupees: float | None = Field(default=None, gt=0)


class FamilyJoinRequest(BaseModel):
    nickname: str = Field(min_length=1, max_length=60)
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    max_spice: int = Field(default=5, ge=0, le=5)
    sub_budget_rupees: float | None = Field(default=None, gt=0)


class FamilyLeaveRequest(BaseModel):
    member_id: str


class FamilyAddItemRequest(BaseModel):
    member_id: str
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=30)
    beneficiary_member_ids: list[str] | None = None
    replace_restaurant: bool = False


class FamilyApproveRequest(BaseModel):
    member_id: str


class FamilyPlaceRequest(BaseModel):
    confirm_high_value: bool = False


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    cfg = custom_settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        seed_database(cfg)
        session_manager = create_session_manager()
        app.state.session_manager = session_manager
        async with session_manager.run():
            yield

    app = FastAPI(
        title="Twiggy Genie",
        version="1.0.0",
        description="Twiggy Commerce API, Remote Streamable HTTP MCP Server, Genie AI Agent, and Genie Family Cart.",
        lifespan=lifespan,
    )
    app.state.settings = cfg

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.allowed_origins),
        allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(MCPGatewayMiddleware)

    @app.exception_handler(GuardrailViolation)
    async def guardrail_exception_handler(request: Request, exc: GuardrailViolation) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
        )

    def get_current_user(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        check_origin_header(request, cfg)
        with db_session(cfg.database_path) as conn:
            return authenticate_bearer(conn, authorization)

    @app.get("/health")
    def health() -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            r_cnt = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
            d_cnt = conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
        return {
            "status": "ok",
            "restaurants": r_cnt,
            "dishes": d_cnt,
            "llm_provider": cfg.llm_provider,
            "mcp_endpoint": "/mcp",
        }

    # --- Auth & Profile ---

    @app.post("/api/auth/signup")
    def signup(body: SignupRequest, request: Request) -> dict[str, Any]:
        check_origin_header(request, cfg)
        with db_session(cfg.database_path) as conn:
            user, token = create_user(
                conn,
                email=body.email,
                password=body.password,
                name=body.name,
                address=body.address,
                city=body.city,
                diet=body.diet,
                allergens=body.allergens,
                budget_rupees=body.budget,
                is_eval_locked=False,
            )
        return {"token": token, "user": user}

    @app.post("/api/auth/login")
    def login(body: LoginRequest, request: Request) -> dict[str, Any]:
        check_origin_header(request, cfg)
        with db_session(cfg.database_path) as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?", (body.email.strip().lower(),)
            ).fetchone()
            if not row or not verify_password(body.password, row["password_hash"]):
                raise HTTPException(status_code=401, detail="Invalid email or password")
            token = issue_token(conn, row["id"])
            user = user_row_to_dict(row)
        return {"token": token, "user": user}

    @app.post("/api/eval/token")
    def eval_token(body: EvalTokenRequest) -> dict[str, str]:
        """Required contract: create an isolated fresh user with locked profile and return bearer token."""
        import secrets

        email = f"eval_{secrets.token_hex(8)}@eval.twiggy.local"
        password = secrets.token_urlsafe(16)
        with db_session(cfg.database_path) as conn:
            _, token = create_user(
                conn,
                email=email,
                password=password,
                name="Eval User",
                address=body.address or f"Central Avenue, {body.city}",
                city=body.city,
                diet=body.diet,
                allergens=body.allergens,
                budget_rupees=body.budget,
                is_eval_locked=True,
            )
        return {"token": token}

    @app.get("/api/profile")
    def get_profile(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        return user

    @app.patch("/api/profile")
    def update_profile(
        body: ProfileUpdateRequest,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        new_budget_paise = rupees_to_paise(body.budget) if body.budget is not None else None
        new_diet, new_allergens, final_budget_paise = tighten_profile(
            user["diet"],
            user["allergens"],
            user["budget_paise"],
            new_diet=body.diet,
            new_allergens=body.allergens,
            new_budget_paise=new_budget_paise,
            is_eval_locked=user["is_eval_locked"],
        )
        new_city = user["city"]
        new_lat = user["lat"]
        new_lng = user["lng"]
        if body.city is not None and body.city.strip():
            new_city = body.city.strip().title()
            if new_city == "Bangalore":
                new_city = "Bengaluru"
            new_lat, new_lng = CITY_CENTERS.get(new_city, (new_lat, new_lng))

        new_name = sanitize_nickname(body.name) if body.name is not None else user["name"]
        new_address = (body.address or user["address"]).strip()[:200]

        with db_session(cfg.database_path) as conn:
            conn.execute(
                """
                UPDATE users
                SET name = ?, address = ?, city = ?, lat = ?, lng = ?,
                    diet = ?, allergens_json = ?, budget_paise = ?
                WHERE id = ?
                """,
                (
                    new_name,
                    new_address,
                    new_city,
                    new_lat,
                    new_lng,
                    new_diet,
                    json.dumps(new_allergens),
                    final_budget_paise,
                    user["id"],
                ),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
            return user_row_to_dict(row)

    # --- Commerce API ---

    @app.get("/api/restaurants")
    def api_search_restaurants(
        city: str | None = None,
        query: str | None = None,
        cuisine: str | None = None,
        max_price: float | None = Query(default=None, gt=0),
        min_rating: float | None = Query(default=None, ge=0, le=5),
        max_spice: int | None = Query(default=None, ge=0, le=5),
        max_eta: int | None = Query(default=None, ge=1),
        open_only: bool = False,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return commerce.search_restaurants(
                conn,
                user,
                city=city,
                query=query,
                cuisine=cuisine,
                max_price_rupees=max_price,
                min_rating=min_rating,
                max_spice=max_spice,
                max_eta_minutes=max_eta,
                open_only=open_only,
            )

    @app.get("/api/restaurants/{restaurant_id}/menu")
    def api_get_menu(
        restaurant_id: str,
        query: str | None = None,
        max_price: float | None = Query(default=None, gt=0),
        max_spice: int | None = Query(default=None, ge=0, le=5),
        include_unsafe: bool = False,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return commerce.get_menu(
                conn,
                user,
                restaurant_id=restaurant_id,
                query=query,
                max_price_rupees=max_price,
                max_spice=max_spice,
                include_unsafe=include_unsafe,
            )

    @app.get("/api/cart")
    def api_view_cart(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return commerce.view_cart(conn, user, settings=cfg)

    @app.post("/api/cart/items")
    def api_add_cart_item(
        body: AddCartItemRequest,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return commerce.add_to_cart(
                conn,
                user,
                dish_id=body.dish_id,
                quantity=body.quantity,
                replace_restaurant=body.replace_restaurant,
            )

    @app.delete("/api/cart/items/{dish_id}")
    def api_remove_cart_item(
        dish_id: str,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return commerce.remove_from_cart(conn, user, dish_id=dish_id)

    @app.delete("/api/cart")
    def api_clear_cart(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return commerce.clear_cart(conn, user)

    @app.post("/api/orders/preview")
    def api_preview_order(
        body: PreviewOrderRequest,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return commerce.preview_order(conn, user, address=body.address, settings=cfg)

    @app.post("/api/orders/place")
    def api_place_order(
        body: PlaceOrderRequest,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return commerce.place_order(
                conn,
                user,
                confirmation_id=body.confirmation_id,
                confirm_high_value=body.confirm_high_value,
                confirm_over_budget=body.confirm_over_budget,
                settings=cfg,
            )

    @app.get("/api/orders")
    def api_list_orders(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return {"orders": commerce.list_orders(conn, user)}

    @app.get("/api/orders/{order_id}")
    def api_track_order(
        order_id: str,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return commerce.track_order(conn, user, order_id=order_id)

    @app.post("/api/orders/{order_id}/cancel")
    def api_cancel_order(
        order_id: str,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return commerce.cancel_order(conn, user, order_id=order_id)

    @app.get("/api/orders/{order_id}/events")
    async def api_order_events(
        order_id: str,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> StreamingResponse:
        async def event_gen() -> AsyncIterator[str]:
            last_status = None
            for _ in range(12):
                with db_session(cfg.database_path) as conn:
                    order = commerce.track_order(conn, user, order_id=order_id)
                if order["status"] != last_status:
                    last_status = order["status"]
                    yield f"event: status\ndata: {json.dumps(order)}\n\n"
                if order["status"] in {"DELIVERED", "CANCELLED"}:
                    break
                await asyncio.sleep(2.0)

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    # --- Genie Chat Agent ---

    @app.post("/api/chat")
    async def api_chat(
        body: ChatRequest,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        return await run_agent_turn(
            user,
            body.message,
            session_id=body.session_id,
            confirm_high_value=body.confirm_high_value,
            confirm_over_budget=body.confirm_over_budget,
            settings=cfg,
        )

    @app.post("/api/chat/stream")
    async def api_chat_stream(
        body: ChatRequest,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> StreamingResponse:
        return StreamingResponse(
            stream_agent_events(
                user,
                body.message,
                session_id=body.session_id,
                confirm_high_value=body.confirm_high_value,
                confirm_over_budget=body.confirm_over_budget,
                settings=cfg,
            ),
            media_type="text/event-stream",
        )

    # --- Genie Family Cart (Phase 2 Bonus Feature) ---

    @app.post("/api/family/tables")
    def api_create_family_table(
        body: FamilyCreateRequest,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            created = family_cart.create_family_table(
                conn,
                user,
                title=body.title,
                city=body.city,
                address=body.address,
                host_nickname=body.host_nickname,
                host_max_spice=body.host_max_spice,
                host_sub_budget_rupees=body.host_sub_budget_rupees,
            )
            ledger = family_cart.get_family_ledger(
                conn, share_code=created["share_code"], settings=cfg
            )
        return {**created, "ledger": ledger}

    @app.get("/api/family/tables/{share_code}")
    def api_get_family_table(share_code: str, request: Request) -> dict[str, Any]:
        check_origin_header(request, cfg)
        with db_session(cfg.database_path) as conn:
            return family_cart.get_family_ledger(conn, share_code=share_code, settings=cfg)

    @app.post("/api/family/tables/{share_code}/join")
    def api_join_family_table(
        share_code: str,
        body: FamilyJoinRequest,
        request: Request,
    ) -> dict[str, Any]:
        check_origin_header(request, cfg)
        with db_session(cfg.database_path) as conn:
            joined = family_cart.join_family_table(
                conn,
                share_code=share_code,
                nickname=body.nickname,
                diet=body.diet,
                allergens=body.allergens,
                max_spice=body.max_spice,
                sub_budget_rupees=body.sub_budget_rupees,
            )
            ledger = family_cart.get_family_ledger(conn, share_code=share_code, settings=cfg)
        return {**joined, "ledger": ledger}

    @app.post("/api/family/tables/{share_code}/leave")
    def api_leave_family_table(
        share_code: str,
        body: FamilyLeaveRequest,
        request: Request,
    ) -> dict[str, Any]:
        check_origin_header(request, cfg)
        with db_session(cfg.database_path) as conn:
            family_cart.leave_family_table(conn, share_code=share_code, member_id=body.member_id)
            return family_cart.get_family_ledger(conn, share_code=share_code, settings=cfg)

    @app.post("/api/family/tables/{share_code}/items")
    def api_add_family_item(
        share_code: str,
        body: FamilyAddItemRequest,
        request: Request,
    ) -> dict[str, Any]:
        check_origin_header(request, cfg)
        with db_session(cfg.database_path) as conn:
            added = family_cart.add_family_item(
                conn,
                share_code=share_code,
                member_id=body.member_id,
                dish_id=body.dish_id,
                quantity=body.quantity,
                beneficiary_member_ids=body.beneficiary_member_ids,
                replace_restaurant=body.replace_restaurant,
            )
            ledger = family_cart.get_family_ledger(conn, share_code=share_code, settings=cfg)
        return {**added, "ledger": ledger}

    @app.delete("/api/family/tables/{share_code}/items/{item_id}")
    def api_remove_family_item(
        share_code: str,
        item_id: str,
        request: Request,
    ) -> dict[str, Any]:
        check_origin_header(request, cfg)
        with db_session(cfg.database_path) as conn:
            family_cart.remove_family_item(conn, share_code=share_code, item_id=item_id)
            return family_cart.get_family_ledger(conn, share_code=share_code, settings=cfg)

    @app.post("/api/family/tables/{share_code}/approve")
    def api_approve_family_table(
        share_code: str,
        body: FamilyApproveRequest,
        request: Request,
    ) -> dict[str, Any]:
        check_origin_header(request, cfg)
        with db_session(cfg.database_path) as conn:
            family_cart.approve_family_table(conn, share_code=share_code, member_id=body.member_id)
            return family_cart.get_family_ledger(conn, share_code=share_code, settings=cfg)

    @app.post("/api/family/tables/{share_code}/place")
    def api_place_family_order(
        share_code: str,
        body: FamilyPlaceRequest,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        with db_session(cfg.database_path) as conn:
            return family_cart.place_family_order(
                conn,
                user,
                share_code=share_code,
                confirm_high_value=body.confirm_high_value,
                settings=cfg,
            )

    # --- Static Web UI ---

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(str(STATIC_DIR / "index.html"))

    return app


app = create_app()
