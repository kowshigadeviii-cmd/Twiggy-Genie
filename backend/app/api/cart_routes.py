from fastapi import APIRouter

from app.services.cart_service import (
    add_to_cart,
    clear_cart,
    get_cart,
    remove_from_cart,
    update_quantity,
)
from app.services.data_loader import load_dishes

router = APIRouter(
    prefix="/cart",
    tags=["Shopping Cart"]
)


@router.get("/")
def view_cart():
    return get_cart()


@router.post("/add/{dish_id}")
def add_dish(dish_id: str, quantity: int = 1):
    dishes = load_dishes()
    result = dishes[dishes["id"].astype(str) == dish_id]

    if result.empty:
        return {"error": "Dish not found"}

    dish = result.iloc[0].to_dict()
    return add_to_cart(dish, quantity)


@router.delete("/remove/{dish_id}")
def remove_dish(dish_id: str):
    return remove_from_cart(dish_id)


@router.put("/update/{dish_id}")
def update_dish(dish_id: str, quantity: int):
    return update_quantity(dish_id, quantity)


@router.delete("/clear")
def empty_cart():
    return clear_cart()