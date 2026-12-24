from datetime import datetime
from uuid import uuid4

orders = []


def place_order(cart_data):
    if not cart_data or not cart_data.get("items"):
        return {"error": "Your cart is empty"}

    order = {
        "order_id": str(uuid4())[:8].upper(),
        "items": cart_data["items"].copy(),
        "total_price": cart_data["total_price"],
        "status": "confirmed",
        "order_date": datetime.now().isoformat()
    }

    orders.append(order)

    return {
        "message": "Order placed successfully",
        "order": order
    }


def get_all_orders():
    return orders


def get_order(order_id):
    for order in orders:
        if order["order_id"] == order_id:
            return order

    return {"error": "Order not found"}


def update_order_status(order_id, status):
    valid_statuses = [
        "confirmed",
        "preparing",
        "out_for_delivery",
        "delivered",
        "cancelled"
    ]

    if status not in valid_statuses:
        return {"error": "Invalid order status"}

    for order in orders:
        if order["order_id"] == order_id:
            order["status"] = status
            return order

    return {"error": "Order not found"}