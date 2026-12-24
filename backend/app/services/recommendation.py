from app.services.data_loader import load_dishes


def recommend_dishes(
    diet=None,
    max_price=None,
    max_spice=None,
    avoid_allergens=None
):
    dishes = load_dishes()

    # Dietary filter
    if diet:
        dishes = dishes[
            dishes["veg_type"].str.lower() == diet.lower()
        ]

    # Price filter
    if max_price is not None:
        dishes = dishes[
            dishes["price"] <= max_price
        ]

    # Spice filter
    if max_spice is not None:
        dishes = dishes[
            dishes["spice_level"] <= max_spice
        ]

    # Allergen filter
    if avoid_allergens:
        for allergen in avoid_allergens:
            dishes = dishes[
                ~dishes["allergens"]
                .fillna("")
                .str.contains(allergen, case=False)
            ]

    # Highest-rated dishes first
    dishes = dishes.sort_values(
        by="rating",
        ascending=False
    )

    return dishes.fillna("").to_dict(orient="records")