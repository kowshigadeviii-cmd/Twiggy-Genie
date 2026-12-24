import json
from typing import Annotated, Optional

import jwt
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import Context, FastMCP
from pydantic import Field

from app.database import SessionLocal
from app.models import User
from app.security import ALGORITHM, SECRET


class JwtTokenVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> Optional[AccessToken]:
        try:
            payload = jwt.decode(token, SECRET, algorithms=[ALGORITHM])
            user_id = int(payload["sub"])
        except Exception:
            return None
        db = SessionLocal()
        try:
            if not db.get(User, user_id):
                return None
        finally:
            db.close()
        return AccessToken(token=token, client_id=str(user_id), scopes=["food"], subject=str(user_id), expires_at=payload.get("exp"))


mcp = FastMCP(
    "Twiggy Genie",
    instructions="Authenticated food ordering tools. Always preview before placing an order.",
    token_verifier=JwtTokenVerifier(),
    auth=AuthSettings(
        issuer_url="http://127.0.0.1:8000",
        resource_server_url="http://127.0.0.1:8000/mcp",
        required_scopes=["food"],
    ),
)


def bearer_user_id(ctx: Context) -> int:
    request = getattr(ctx.request_context, "request", None)
    authorization = request.headers.get("authorization") if request else None
    if not authorization or not authorization.lower().startswith("bearer "):
        raise PermissionError("Bearer authentication required")
    token = authorization.split(" ", 1)[1].strip()
    payload = jwt.decode(token, SECRET, algorithms=[ALGORITHM])
    return int(payload["sub"])


@mcp.tool()
def search_restaurants(
    city: str = "",
    cuisine: str = "",
    max_price_band: int = Field(default=4, ge=1, le=4),
    open_only: bool = False,
):
    """Search restaurants while preserving the official dataset fields."""
    from app.services.data_loader import load_restaurants

    rows = load_restaurants()
    if city:
        rows = rows[rows["city"].str.lower() == city.lower()]
    if cuisine:
        rows = rows[rows["cuisine"].str.lower() == cuisine.lower()]
    rows = rows[rows["price_band"] <= max_price_band]
    if open_only:
        rows = rows[rows["is_open"] == True]
    return rows.fillna("").to_dict(orient="records")


@mcp.tool()
def get_menu(
    restaurant_id: str,
    diet: str = "",
    max_price: float = 0,
    spice_level: int = Field(default=0, ge=0, le=5),
):
    """Get a restaurant menu with optional diet, budget and spice filters."""
    from app.api.commerce_routes import diet_allowed
    from app.services.data_loader import load_dishes

    rows = load_dishes()
    rows = rows[rows["restaurant_id"].astype(str) == restaurant_id]
    if diet:
        rows = rows[rows.apply(lambda r: diet_allowed(r.to_dict(), diet), axis=1)]
    if max_price > 0:
        rows = rows[rows["price"] <= max_price]
    if spice_level > 0:
        rows = rows[rows["spice_level"] <= spice_level]
    return rows.fillna("").to_dict(orient="records")


@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, quantity: int = Field(default=1, ge=1, le=20)):
    """Add a safe, in-stock dish to the authenticated user's cart."""
    from app.api.commerce_routes import add_cart, CartRequest

    db = SessionLocal()
    try:
        user = db.get(User, bearer_user_id(ctx))
        if not user:
            raise PermissionError("User not found")
        return add_cart(CartRequest(dish_id=dish_id, quantity=quantity), db=db, user=user)
    finally:
        db.close()


@mcp.tool()
def view_cart(ctx: Context):
    """View the authenticated user's cart."""
    from app.api.commerce_routes import view_cart as view

    db = SessionLocal()
    try:
        user = db.get(User, bearer_user_id(ctx))
        if not user:
            raise PermissionError("User not found")
        return view(db=db, user=user)
    finally:
        db.close()


@mcp.tool()
def preview_order(ctx: Context):
    """Create a 10-minute confirmation ID tied to the exact user cart."""
    from app.api.commerce_routes import preview_order as preview

    db = SessionLocal()
    try:
        user = db.get(User, bearer_user_id(ctx))
        if not user:
            raise PermissionError("User not found")
        return preview(db=db, user=user)
    finally:
        db.close()


@mcp.tool()
def place_order(ctx: Context, confirmation_id: str):
    """Place an order only with a valid, unexpired preview confirmation ID."""
    from app.api.commerce_routes import PlaceRequest, place_order as place

    db = SessionLocal()
    try:
        user = db.get(User, bearer_user_id(ctx))
        if not user:
            raise PermissionError("User not found")
        return place(PlaceRequest(confirmation_id=confirmation_id), db=db, user=user)
    finally:
        db.close()


@mcp.tool()
def track_order(ctx: Context, order_id: str):
    """Track an order owned by the authenticated user."""
    from app.api.commerce_routes import track_order as track

    db = SessionLocal()
    try:
        user = db.get(User, bearer_user_id(ctx))
        if not user:
            raise PermissionError("User not found")
        return track(order_id, db=db, user=user)
    finally:
        db.close()


@mcp.tool()
def cancel_order(ctx: Context, order_id: str):
    """Cancel a cancellable order owned by the authenticated user."""
    from app.api.commerce_routes import cancel_order as cancel

    db = SessionLocal()
    try:
        user = db.get(User, bearer_user_id(ctx))
        if not user:
            raise PermissionError("User not found")
        return cancel(order_id, db=db, user=user)
    finally:
        db.close()


mcp_app = mcp.streamable_http_app()
