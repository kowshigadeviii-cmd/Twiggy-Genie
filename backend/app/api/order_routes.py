from fastapi import APIRouter

from app.services.cart_service import clear_cart, get_cart
from app.services.order_service import (
    get_all_orders,
    get_order,
    place_order,
    update_order_status,
)

router = APIRouter(
    prefix="/orders",
    tags=["Order Management"]
)


@router.post("/place")
def create_order():
    cart_data = get_cart()

    result = place_order(cart_data)

    if "order" in result:
        clear_cart()

    return result


@router.get("/")
def view_orders():
    return get_all_orders()


@router.get("/{order_id}")
def view_order(order_id: str):
    return get_order(order_id)


@router.put("/{order_id}/status")
def change_order_status(order_id: str, status: str):
    return update_order_status(order_id, status)