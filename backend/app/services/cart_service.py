cart = []


def add_to_cart(dish, quantity=1):
    if quantity <= 0:
        return {"error": "Quantity must be greater than zero"}

    for item in cart:
        if item["dish_id"] == dish["id"]:
            item["quantity"] += quantity
            return {"message": "Cart updated", "cart": cart}

    cart.append({
        "dish_id": dish["id"],
        "name": dish["name"],
        "price": float(dish["price"]),
        "quantity": quantity
    })

    return {"message": "Dish added to cart", "cart": cart}


def remove_from_cart(dish_id):
    global cart

    cart = [
        item for item in cart
        if item["dish_id"] != dish_id
    ]

    return {"message": "Cart updated", "cart": cart}


def update_quantity(dish_id, quantity):
    if quantity <= 0:
        return remove_from_cart(dish_id)

    for item in cart:
        if item["dish_id"] == dish_id:
            item["quantity"] = quantity
            return {"message": "Quantity updated", "cart": cart}

    return {"error": "Dish not found in cart"}


def get_cart():
    total = sum(
        item["price"] * item["quantity"]
        for item in cart
    )

    return {
        "items": cart,
        "total_items": sum(item["quantity"] for item in cart),
        "total_price": round(total, 2)
    }


def clear_cart():
    cart.clear()
    return {"message": "Cart cleared"}