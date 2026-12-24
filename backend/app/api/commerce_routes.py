import hashlib
import hmac
import json
import logging
import math
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
import requests
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CartItem, Confirmation, GroupOrder, GroupOrderItem, Order, Payment, User
from app.security import current_user
from app.services.data_loader import load_dishes, load_restaurants


router = APIRouter(prefix="/api", tags=["Commerce"])
logger = logging.getLogger(__name__)


class CartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)


class CartQuantityRequest(BaseModel):
    quantity: int = Field(default=1, ge=0, le=20)


class PlaceRequest(BaseModel):
    confirmation_id: str


class PaymentCreateRequest(BaseModel):
    confirmation_id: str
    customer_name: str = Field(min_length=1, max_length=255)
    contact_phone: str = Field(min_length=7, max_length=30)
    delivery_address: str = Field(min_length=5, max_length=2000)


class PaymentVerifyRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class PaymentFailureRequest(BaseModel):
    reason: str = Field(default="Payment was not completed", max_length=500)


class GroupAddRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)
    added_by: str = Field(default="Guest", min_length=1, max_length=80)


def payment_credentials() -> tuple[str, str]:
    key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    if not key_id or not key_secret:
        raise HTTPException(status_code=503, detail="Razorpay test credentials are not configured")
    if not key_id.startswith("rzp_test_"):
        raise HTTPException(status_code=503, detail="Twiggy Genie accepts Razorpay test-mode keys only")
    return key_id, key_secret


def payment_request(method: str, url: str, key_id: str, key_secret: str, **kwargs) -> dict:
    try:
        response = requests.request(method, url, auth=(key_id, key_secret), timeout=12, **kwargs)
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail="Could not reach Razorpay. Please try again.") from exc
    try:
        body = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="Razorpay returned an invalid response") from exc
    if not response.ok:
        raise HTTPException(status_code=502, detail="Razorpay could not process the payment request")
    return body


def payment_checkout_context(db: Session, user: User, confirmation_id: str):
    confirmation = db.get(Confirmation, confirmation_id)
    if not confirmation or confirmation.user_id != user.id:
        raise HTTPException(status_code=400, detail="Invalid confirmation ID")
    if confirmation.consumed:
        raise HTTPException(status_code=409, detail="Confirmation ID has already been used")
    if confirmation.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Confirmation ID has expired")
    items, subtotal = cart_snapshot(db, user)
    if not items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    if confirmation.cart_hash != cart_hash(items):
        raise HTTPException(status_code=400, detail="Cart changed after preview")
    restaurant_ids = {item["restaurant_id"] for item in items}
    if len(restaurant_ids) != 1:
        raise HTTPException(status_code=400, detail="Cart must contain dishes from one restaurant")
    restaurant = restaurant_by_id(items[0]["restaurant_id"])
    if not bool(restaurant["is_open"]):
        raise HTTPException(status_code=400, detail="Restaurant is currently closed")
    allergens = [value for value in user.allergens.split(";") if value]
    for item in items:
        dish = dish_by_id(item["dish_id"])
        if not diet_allowed(dish, user.diet) or not allergen_safe(dish, allergens):
            raise HTTPException(status_code=400, detail="Cart violates dietary or allergen restrictions")
    return confirmation, items, subtotal, restaurant


def group_snapshot(db: Session, group: GroupOrder) -> dict:
    items = []
    subtotal = 0.0
    for row in db.query(GroupOrderItem).filter(GroupOrderItem.group_order_id == group.id).all():
        dish = dish_by_id(row.dish_id)
        line_total = round(float(dish["price"]) * row.quantity, 2)
        items.append({
            "dish_id": row.dish_id,
            "name": dish["name"],
            "restaurant_id": dish["restaurant_id"],
            "price": float(dish["price"]),
            "quantity": row.quantity,
            "subtotal": line_total,
            "added_by": row.added_by,
        })
        subtotal += line_total
    return {"items": items, "subtotal": round(subtotal, 2), "total": round(subtotal + (40 if items else 0), 2)}


def get_group_by_token(db: Session, token: str) -> GroupOrder:
    group = db.query(GroupOrder).filter(GroupOrder.token == token).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group order not found")
    return group


def dish_by_id(dish_id: str) -> dict:
    rows = load_dishes()
    match = rows[rows["id"].astype(str) == dish_id]
    if match.empty:
        raise HTTPException(status_code=404, detail="Dish not found")
    return match.iloc[0].fillna("").to_dict()


def restaurant_by_id(restaurant_id: str) -> dict:
    rows = load_restaurants()
    match = rows[rows["id"].astype(str) == restaurant_id]
    if match.empty:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return match.iloc[0].fillna("").to_dict()


def normalize_allergens(value) -> list[str]:
    if isinstance(value, list):
        return [str(x).strip().lower() for x in value if str(x).strip()]
    if value is None:
        return []
    return [x.strip().lower() for x in str(value).replace(",", ";").split(";") if x.strip()]


def diet_allowed(dish: dict, diet: str) -> bool:
    veg_type = str(dish.get("veg_type", "")).lower()
    if diet == "jain":
        return veg_type == "veg" and bool(dish.get("jain_friendly", False))
    if diet == "veg":
        return veg_type == "veg"
    if diet in {"egg", "eggetarian"}:
        return veg_type in {"veg", "egg"}
    return True


def allergen_safe(dish: dict, declared: list[str]) -> bool:
    dish_allergens = normalize_allergens(dish.get("allergens"))
    return not set(declared).intersection(dish_allergens)


def cart_snapshot(db: Session, user: User) -> tuple[list[dict], float]:
    items = []
    subtotal = 0.0
    for row in db.query(CartItem).filter(CartItem.user_id == user.id).all():
        dish = dish_by_id(row.dish_id)
        line = {
            "dish_id": row.dish_id,
            "name": dish["name"],
            "restaurant_id": dish["restaurant_id"],
            "price": float(dish["price"]),
            "quantity": row.quantity,
            "subtotal": round(float(dish["price"]) * row.quantity, 2),
        }
        subtotal += line["subtotal"]
        items.append(line)
    return items, round(subtotal, 2)


def cart_hash(items: list[dict]) -> str:
    stable = json.dumps(sorted(items, key=lambda x: x["dish_id"]), sort_keys=True)
    return hashlib.sha256(stable.encode()).hexdigest()


def haversine_minutes(lat1, lng1, lat2, lng2) -> int:
    if lat1 is None or lng1 is None:
        return 30
    radius_km = 6371
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    dl = math.radians(float(lng2) - float(lng1))
    dp = p2 - p1
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    km = radius_km * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return max(5, round(km / 25 * 60))


@router.get("/restaurants")
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    max_price_band: int | None = Query(None, ge=1, le=4),
    open_only: bool = False,
):
    rows = load_restaurants()
    if city:
        rows = rows[rows["city"].str.lower() == city.lower()]
    if cuisine:
        rows = rows[rows["cuisine"].str.lower() == cuisine.lower()]
    if min_rating is not None:
        rows = rows[rows["rating"] >= min_rating]
    if max_price_band is not None:
        rows = rows[rows["price_band"] <= max_price_band]
    if open_only:
        rows = rows[rows["is_open"] == True]
    return rows.fillna("").to_dict(orient="records")


@router.get("/restaurants/{restaurant_id}")
def get_restaurant(restaurant_id: str):
    return restaurant_by_id(restaurant_id)


@router.get("/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    diet: str | None = None,
    max_price: float | None = None,
    spice_level: int | None = Query(None, ge=1, le=5),
):
    restaurant_by_id(restaurant_id)
    rows = load_dishes()
    rows = rows[rows["restaurant_id"].astype(str) == restaurant_id]
    if diet:
        rows = rows[rows.apply(lambda r: diet_allowed(r.to_dict(), diet), axis=1)]
    if max_price is not None:
        rows = rows[rows["price"] <= max_price]
    if spice_level is not None:
        rows = rows[rows["spice_level"] <= spice_level]
    return rows.fillna("").to_dict(orient="records")


@router.get("/dishes")
def search_dishes(
    query: str | None = None,
    diet: str | None = None,
    allergens: str | None = None,
    max_price: float | None = None,
    spice_level: int | None = Query(None, ge=1, le=5),
):
    rows = load_dishes()
    if query:
        mask = rows.astype(str).apply(lambda column: column.str.contains(query, case=False, regex=False)).any(axis=1)
        rows = rows[mask]
    if diet:
        rows = rows[rows.apply(lambda r: diet_allowed(r.to_dict(), diet), axis=1)]
    if allergens:
        avoid = [x.strip().lower() for x in allergens.split(",")]
        rows = rows[rows.apply(lambda r: allergen_safe(r.to_dict(), avoid), axis=1)]
    if max_price is not None:
        rows = rows[rows["price"] <= max_price]
    if spice_level is not None:
        rows = rows[rows["spice_level"] <= spice_level]
    return rows.fillna("").to_dict(orient="records")


@router.get("/cart")
def view_cart(db: Session = Depends(get_db), user: User = Depends(current_user)):
    items, subtotal = cart_snapshot(db, user)
    return {"items": items, "subtotal": subtotal, "delivery_fee": 40 if items else 0, "total": round(subtotal + (40 if items else 0), 2)}


@router.post("/cart")
def add_cart(payload: CartRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    dish = dish_by_id(payload.dish_id)
    allergens = [x for x in user.allergens.split(";") if x]
    if not diet_allowed(dish, user.diet):
        raise HTTPException(status_code=400, detail="Dish violates your dietary preference")
    if not allergen_safe(dish, allergens):
        raise HTTPException(status_code=400, detail="Dish contains a declared allergen")
    restaurant = restaurant_by_id(dish["restaurant_id"])
    if not bool(restaurant["is_open"]):
        raise HTTPException(status_code=400, detail="Restaurant is currently closed")
    existing = db.query(CartItem).filter(CartItem.user_id == user.id, CartItem.dish_id == payload.dish_id).first()
    if existing:
        existing.quantity = min(existing.quantity + payload.quantity, 20)
    else:
        db.add(CartItem(user_id=user.id, dish_id=payload.dish_id, quantity=payload.quantity))
    db.commit()
    return view_cart(db=db, user=user)


@router.put("/cart/{dish_id}")
def update_cart(dish_id: str, payload: CartQuantityRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.query(CartItem).filter(CartItem.user_id == user.id, CartItem.dish_id == dish_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Dish not in cart")
    if payload.quantity == 0:
        db.delete(row)
    else:
        row.quantity = payload.quantity
    db.commit()
    return view_cart(db=db, user=user)


@router.delete("/cart/{dish_id}")
def remove_cart(dish_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.query(CartItem).filter(CartItem.user_id == user.id, CartItem.dish_id == dish_id).first()
    if row:
        db.delete(row)
        db.commit()
    return view_cart(db=db, user=user)


@router.post("/orders/preview")
def preview_order(db: Session = Depends(get_db), user: User = Depends(current_user)):
    items, subtotal = cart_snapshot(db, user)
    if not items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    restaurant_ids = {item["restaurant_id"] for item in items}
    if len(restaurant_ids) != 1:
        raise HTTPException(status_code=400, detail="Cart must contain dishes from one restaurant")
    restaurant = restaurant_by_id(items[0]["restaurant_id"])
    if not bool(restaurant["is_open"]):
        raise HTTPException(status_code=400, detail="Restaurant is currently closed")
    allergens = [x for x in user.allergens.split(";") if x]
    for item in items:
        dish = dish_by_id(item["dish_id"])
        if not diet_allowed(dish, user.diet) or not allergen_safe(dish, allergens):
            raise HTTPException(status_code=400, detail="Cart violates dietary or allergen restrictions")
    delivery_fee = 40.0
    total = round(subtotal + delivery_fee, 2)
    prep = max(int(dish_by_id(item["dish_id"]).get("prep_minutes", 20)) for item in items)
    eta = prep + haversine_minutes(restaurant["lat"], restaurant["lng"], 12.9716, 77.5946)
    confirmation_id = str(uuid.uuid4())
    db.add(Confirmation(id=confirmation_id, user_id=user.id, cart_hash=cart_hash(items), expires_at=datetime.utcnow() + timedelta(minutes=10)))
    db.commit()
    return {
        "confirmation_id": confirmation_id,
        "expires_in_minutes": 10,
        "items": items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": total,
        "eta_minutes": eta,
        "requires_extra_confirmation": total > 2000,
    }


@router.post("/orders/place")
def place_order(payload: PlaceRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    items, subtotal = cart_snapshot(db, user)
    confirmation = db.get(Confirmation, payload.confirmation_id)
    if not confirmation or confirmation.user_id != user.id:
        raise HTTPException(status_code=400, detail="Invalid confirmation ID")
    if confirmation.consumed:
        raise HTTPException(status_code=409, detail="Confirmation ID has already been used")
    if db.query(Payment).filter(
        Payment.confirmation_id == confirmation.id,
        Payment.status == "CREATED",
    ).first():
        raise HTTPException(status_code=409, detail="A payment is already in progress for this confirmation")
    if confirmation.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Confirmation ID has expired")
    if confirmation.cart_hash != cart_hash(items):
        raise HTTPException(status_code=400, detail="Cart changed after preview")
    if not items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    restaurant_ids = {item["restaurant_id"] for item in items}
    if len(restaurant_ids) != 1:
        raise HTTPException(status_code=400, detail="Cart must contain dishes from one restaurant")
    restaurant = restaurant_by_id(items[0]["restaurant_id"])
    if not bool(restaurant["is_open"]):
        raise HTTPException(status_code=400, detail="Restaurant is currently closed")
    total = round(subtotal + 40, 2)
    prep = max(int(dish_by_id(item["dish_id"]).get("prep_minutes", 20)) for item in items)
    eta = prep + haversine_minutes(restaurant["lat"], restaurant["lng"], 12.9716, 77.5946)
    order_id = "TG-" + uuid.uuid4().hex[:10].upper()
    order = Order(id=order_id, user_id=user.id, items_json=json.dumps(items), subtotal=subtotal, delivery_fee=40, total=total, status="PLACED", eta_minutes=eta)
    confirmation.consumed = True
    db.add(order)
    db.query(CartItem).filter(CartItem.user_id == user.id).delete()
    db.commit()
    db.refresh(order)
    return {"order_id": order.id, "status": order.status, "total": order.total, "eta_minutes": order.eta_minutes}


@router.get("/orders")
def list_orders(db: Session = Depends(get_db), user: User = Depends(current_user)):
    result = []
    for order in db.query(Order).filter(Order.user_id == user.id).order_by(Order.created_at.desc()).all():
        result.append({
            "order_id": order.id,
            "status": order.status,
            "total": order.total,
            "eta_minutes": order.eta_minutes,
            "items": json.loads(order.items_json),
            "customer_name": order.customer_name,
            "contact_phone": order.contact_phone,
            "delivery_address": order.delivery_address,
            "created_at": order.created_at.isoformat(),
        })
    return result


@router.get("/orders/{order_id}")
def track_order(order_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Order not found")
    return {
        "order_id": order.id,
        "status": order.status,
        "total": order.total,
        "eta_minutes": order.eta_minutes,
        "items": json.loads(order.items_json),
        "customer_name": order.customer_name,
        "contact_phone": order.contact_phone,
        "delivery_address": order.delivery_address,
    }


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status not in {"PLACED", "ACCEPTED"}:
        raise HTTPException(status_code=400, detail="Order can no longer be cancelled")
    order.status = "CANCELLED"
    db.commit()
    return {"order_id": order.id, "status": order.status}


@router.post("/orders/{order_id}/advance")
def advance_order(order_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Order not found")
    lifecycle = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    if order.status not in lifecycle:
        raise HTTPException(status_code=400, detail="Order is not in an active lifecycle")
    index = lifecycle.index(order.status)
    if index == len(lifecycle) - 1:
        return {"order_id": order.id, "status": order.status}
    order.status = lifecycle[index + 1]
    db.commit()
    return {"order_id": order.id, "status": order.status}


@router.post("/payments/create")
def create_payment(
    payload: PaymentCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if not payload.customer_name.strip() or len(payload.delivery_address.strip()) < 5:
        raise HTTPException(status_code=422, detail="Enter a customer name and complete delivery address")
    phone_digits = re.sub(r"\D", "", payload.contact_phone)
    if not 7 <= len(phone_digits) <= 15:
        raise HTTPException(status_code=422, detail="Enter a valid contact phone number")
    confirmation, items, subtotal, _ = payment_checkout_context(db, user, payload.confirmation_id)
    if db.query(Payment).filter(Payment.confirmation_id == confirmation.id).first():
        raise HTTPException(status_code=409, detail="Create a new order preview before retrying payment")

    amount = round(subtotal + 40, 2)
    key_id, key_secret = payment_credentials()
    gateway_order = payment_request(
        "POST",
        "https://api.razorpay.com/v1/orders",
        key_id,
        key_secret,
        json={
            "amount": int(round(amount * 100)),
            "currency": "INR",
            "receipt": f"tg-{uuid.uuid4().hex[:20]}",
            "notes": {"user_id": str(user.id), "confirmation_id": confirmation.id},
        },
    )
    razorpay_order_id = gateway_order.get("id")
    if (
        not razorpay_order_id
        or gateway_order.get("amount") != int(round(amount * 100))
        or gateway_order.get("currency") != "INR"
    ):
        raise HTTPException(status_code=502, detail="Razorpay returned an invalid order")

    payment = Payment(
        user_id=user.id,
        confirmation_id=confirmation.id,
        razorpay_order_id=razorpay_order_id,
        amount=amount,
        status="CREATED",
        customer_name=payload.customer_name.strip(),
        contact_phone=payload.contact_phone.strip(),
        delivery_address=payload.delivery_address.strip(),
        items_json=json.dumps(items),
    )
    db.add(payment)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A payment already exists for this order preview") from exc

    return {
        "payment_record_id": payment.id,
        "key_id": key_id,
        "razorpay_order_id": payment.razorpay_order_id,
        "amount": int(round(payment.amount * 100)),
        "currency": "INR",
        "customer_name": payment.customer_name,
        "customer_email": user.email,
        "contact_phone": payment.contact_phone,
    }


@router.post("/payments/verify")
def verify_payment(
    payload: PaymentVerifyRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    payment = db.query(Payment).filter(
        Payment.razorpay_order_id == payload.razorpay_order_id,
        Payment.user_id == user.id,
    ).with_for_update().first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment order not found")
    if payment.status == "PAID" and payment.order_id:
        order = db.get(Order, payment.order_id)
        return {"payment_status": "PAID", "order_id": order.id, "status": order.status, "total": order.total}
    if payment.status != "CREATED":
        raise HTTPException(status_code=409, detail="This payment is no longer active")

    key_id, key_secret = payment_credentials()
    expected_signature = hmac.new(
        key_secret.encode(),
        f"{payload.razorpay_order_id}|{payload.razorpay_payment_id}".encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_signature, payload.razorpay_signature):
        payment.status = "FAILED"
        payment.failure_reason = "Payment signature verification failed"
        db.commit()
        raise HTTPException(status_code=400, detail="Payment signature verification failed")

    gateway_payment = payment_request(
        "GET",
        f"https://api.razorpay.com/v1/payments/{payload.razorpay_payment_id}",
        key_id,
        key_secret,
    )
    if (
        gateway_payment.get("order_id") != payment.razorpay_order_id
        or gateway_payment.get("amount") != int(round(payment.amount * 100))
        or gateway_payment.get("currency") != "INR"
        or gateway_payment.get("status") != "captured"
    ):
        payment.status = "FAILED"
        payment.failure_reason = "Razorpay did not confirm a captured payment for this order"
        db.commit()
        raise HTTPException(status_code=400, detail="Razorpay has not confirmed a captured payment")

    confirmation = db.get(Confirmation, payment.confirmation_id)
    if not confirmation or confirmation.user_id != user.id or confirmation.consumed:
        raise HTTPException(status_code=409, detail="Order confirmation is no longer available")

    items = json.loads(payment.items_json)
    subtotal = round(sum(float(item["subtotal"]) for item in items), 2)
    restaurant = restaurant_by_id(items[0]["restaurant_id"])
    prep = max(int(dish_by_id(item["dish_id"]).get("prep_minutes", 20)) for item in items)
    eta = prep + haversine_minutes(restaurant["lat"], restaurant["lng"], 12.9716, 77.5946)
    order_id = "TG-" + uuid.uuid4().hex[:10].upper()
    order = Order(
        id=order_id,
        user_id=user.id,
        items_json=json.dumps(items),
        subtotal=subtotal,
        delivery_fee=round(payment.amount - subtotal, 2),
        total=payment.amount,
        status="PLACED",
        eta_minutes=eta,
        customer_name=payment.customer_name,
        contact_phone=payment.contact_phone,
        delivery_address=payment.delivery_address,
    )
    payment.status = "PAID"
    payment.razorpay_payment_id = payload.razorpay_payment_id
    payment.signature = payload.razorpay_signature
    payment.payment_method = gateway_payment.get("method")
    payment.order_id = order_id
    confirmation.consumed = True
    db.add(order)
    current_items, _ = cart_snapshot(db, user)
    if confirmation.cart_hash == cart_hash(current_items):
        db.query(CartItem).filter(CartItem.user_id == user.id).delete()
    db.commit()
    return {"payment_status": payment.status, "order_id": order.id, "status": order.status, "total": order.total}


@router.post("/payments/{payment_record_id}/failed")
def fail_payment(
    payment_record_id: int,
    payload: PaymentFailureRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    payment = db.get(Payment, payment_record_id)
    if not payment or payment.user_id != user.id:
        raise HTTPException(status_code=404, detail="Payment order not found")
    if payment.status == "CREATED":
        payment.status = "FAILED"
        payment.failure_reason = payload.reason.strip() or "Payment was not completed"
        db.commit()
    return {"payment_status": payment.status}


@router.get("/payments")
def list_payments(db: Session = Depends(get_db), user: User = Depends(current_user)):
    payments = db.query(Payment).filter(
        Payment.user_id == user.id,
    ).order_by(Payment.created_at.desc()).all()
    return [{
        "payment_id": payment.razorpay_payment_id,
        "razorpay_order_id": payment.razorpay_order_id,
        "order_id": payment.order_id,
        "amount": payment.amount,
        "status": payment.status,
        "payment_method": payment.payment_method,
        "failure_reason": payment.failure_reason,
        "created_at": payment.created_at.isoformat(),
    } for payment in payments]


@router.post("/group-orders")
def create_group_order(db: Session = Depends(get_db), user: User = Depends(current_user)):
    group = GroupOrder(token=secrets.token_urlsafe(32), owner_user_id=user.id)
    db.add(group)
    db.commit()
    db.refresh(group)
    return {"token": group.token, "status": group.status, **group_snapshot(db, group)}


@router.get("/group-orders/{token}")
def view_group_order(token: str, db: Session = Depends(get_db)):
    group = get_group_by_token(db, token)
    return {"status": group.status, **group_snapshot(db, group)}


@router.post("/group-orders/{token}/items")
def add_group_order_item(token: str, payload: GroupAddRequest, db: Session = Depends(get_db)):
    group = get_group_by_token(db, token)
    if group.status != "OPEN":
        raise HTTPException(status_code=410, detail="This group order is closed")
    dish = dish_by_id(payload.dish_id)
    restaurant = restaurant_by_id(dish["restaurant_id"])
    if not bool(restaurant["is_open"]):
        raise HTTPException(status_code=400, detail="Restaurant is currently closed")
    owner = db.get(User, group.owner_user_id)
    allergens = [value for value in owner.allergens.split(";") if value]
    if not diet_allowed(dish, owner.diet) or not allergen_safe(dish, allergens):
        raise HTTPException(status_code=400, detail="Dish violates the group organizer's dietary or allergen restrictions")

    rows = db.query(GroupOrderItem).filter(GroupOrderItem.group_order_id == group.id).all()
    if rows and any(dish_by_id(row.dish_id)["restaurant_id"] != dish["restaurant_id"] for row in rows):
        raise HTTPException(status_code=400, detail="A group order can contain dishes from one restaurant")
    existing = next((row for row in rows if row.dish_id == payload.dish_id), None)
    if existing:
        if existing.quantity + payload.quantity > 20:
            raise HTTPException(status_code=400, detail="A dish cannot exceed 20 items")
        existing.quantity += payload.quantity
        existing.added_by = payload.added_by.strip()
    else:
        db.add(GroupOrderItem(
            group_order_id=group.id,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
            added_by=payload.added_by.strip(),
        ))
    db.commit()
    return {"status": group.status, **group_snapshot(db, group)}


@router.post("/group-orders/{token}/merge")
def merge_group_order(
    token: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    group = get_group_by_token(db, token)
    if group.owner_user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the group organizer can merge this order")
    if group.status != "OPEN":
        raise HTTPException(status_code=410, detail="This group order is already closed")
    snapshot = group_snapshot(db, group)
    if not snapshot["items"]:
        raise HTTPException(status_code=400, detail="Group order is empty")
    existing_items, _ = cart_snapshot(db, user)
    restaurant_ids = {item["restaurant_id"] for item in existing_items + snapshot["items"]}
    if len(restaurant_ids) != 1:
        raise HTTPException(status_code=400, detail="Clear your cart before merging dishes from another restaurant")

    allergens = [value for value in user.allergens.split(";") if value]
    for item in snapshot["items"]:
        dish = dish_by_id(item["dish_id"])
        if not diet_allowed(dish, user.diet) or not allergen_safe(dish, allergens):
            raise HTTPException(status_code=400, detail="Group order violates your dietary or allergen restrictions")
        row = db.query(CartItem).filter(
            CartItem.user_id == user.id,
            CartItem.dish_id == item["dish_id"],
        ).first()
        quantity = item["quantity"] + (row.quantity if row else 0)
        if quantity > 20:
            raise HTTPException(status_code=400, detail="A dish cannot exceed 20 items in your cart")
        if row:
            row.quantity = quantity
        else:
            db.add(CartItem(user_id=user.id, dish_id=item["dish_id"], quantity=quantity))

    group.status = "MERGED"
    db.commit()
    items, subtotal = cart_snapshot(db, user)
    return {"status": group.status, "items": items, "subtotal": subtotal, "delivery_fee": 40, "total": round(subtotal + 40, 2)}


@router.get("/recommendations/smart")
def smart_recommendations(
    city: str | None = None,
    user: User = Depends(current_user),
):
    local_now = datetime.now(ZoneInfo("Asia/Kolkata"))
    if 5 <= local_now.hour < 11:
        time_period = "breakfast"
        time_terms = ("idli", "dosa", "poha", "upma", "paratha", "pancake", "omelette", "sandwich")
    elif 11 <= local_now.hour < 16:
        time_period = "lunch"
        time_terms = ("thali", "biryani", "rice", "meal", "curry", "dal", "roti", "naan")
    else:
        time_period = "dinner"
        time_terms = ("soup", "noodle", "pasta", "grill", "paneer", "curry", "pizza", "biryani")

    selected_city = (city or user.city).strip()
    restaurants = load_restaurants()
    city_rows = restaurants[restaurants["city"].str.lower() == selected_city.lower()] if selected_city else restaurants.iloc[0:0]
    weather = "unknown"
    weather_status = "unavailable"
    if not city_rows.empty:
        location = city_rows.iloc[0]
        try:
            response = requests.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": float(location["lat"]),
                    "longitude": float(location["lng"]),
                    "current": "temperature_2m,precipitation,weather_code",
                    "timezone": "Asia/Kolkata",
                },
                timeout=3,
            )
            response.raise_for_status()
            current = response.json().get("current", {})
            temperature = float(current["temperature_2m"])
            precipitation = float(current["precipitation"])
            code = int(current["weather_code"])
            if precipitation > 0 or code in {51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99}:
                weather = "rainy"
            elif temperature >= 30:
                weather = "hot"
            elif temperature <= 12:
                weather = "cold"
            else:
                weather = "clear"
            weather_status = "current"
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            logger.warning("Weather lookup failed for city %s: %s", selected_city, exc)

    weather_terms = {
        "rainy": ("soup", "chai", "tea", "coffee", "hot", "curry", "rasam", "noodle", "spicy"),
        "cold": ("soup", "chai", "tea", "coffee", "hot", "curry", "rasam", "noodle"),
        "hot": ("salad", "lassi", "juice", "ice", "cool", "curd", "yogurt"),
        "clear": (),
        "unknown": (),
    }[weather]
    dishes = load_dishes()
    dishes = dishes[dishes["price"] <= user.budget]
    dishes = dishes[dishes.apply(lambda row: diet_allowed(row.to_dict(), user.diet), axis=1)]
    allergens = [value for value in user.allergens.split(";") if value]
    dishes = dishes[dishes.apply(lambda row: allergen_safe(row.to_dict(), allergens), axis=1)]

    def suggestion_score(row):
        name = str(row["name"]).lower()
        matches = sum(term in name for term in time_terms) * 2
        matches += sum(term in name for term in weather_terms) * 2
        return matches + float(row["rating"]) / 5

    dishes = dishes.copy()
    dishes["_suggestion_score"] = dishes.apply(suggestion_score, axis=1)
    dishes = dishes.sort_values(["_suggestion_score", "rating"], ascending=[False, False])
    return {
        "city": selected_city,
        "time_period": time_period,
        "weather": weather,
        "weather_status": weather_status,
        "recommendations": dishes.drop(columns=["_suggestion_score"]).head(10).fillna("").to_dict(orient="records"),
    }
