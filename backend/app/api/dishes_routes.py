from fastapi import APIRouter, HTTPException, Query

from app.services.data_loader import load_dishes, load_restaurants

router = APIRouter(
    prefix="/dishes",
    tags=["Dishes"]
)


# 1. Get all dishes
@router.get("/")
def get_dishes():
    data = load_dishes()
    return data.fillna("").to_dict(orient="records")


# 2. Search dishes
@router.get("/search")
def search_dishes(query: str = Query(..., min_length=1)):
    data = load_dishes()

    result = data[
        data.astype(str).apply(
            lambda row: row.str.contains(
                query,
                case=False,
                regex=False
            ).any(),
            axis=1
        )
    ]

    return result.fillna("").to_dict(orient="records")


# 3. Get dishes by restaurant ID
@router.get("/restaurant/{restaurant_id}")
def get_dishes_by_restaurant(restaurant_id: str):

    restaurants = load_restaurants()
    dishes = load_dishes()

    restaurant = restaurants[
        restaurants["id"].astype(str) == restaurant_id
    ]

    if restaurant.empty:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    result = dishes[
        dishes["restaurant_id"].astype(str) == restaurant_id
    ]

    return result.fillna("").to_dict(orient="records")


# 4. Filter vegetarian dishes
@router.get("/filter/veg")
def filter_veg_dishes():

    data = load_dishes()

    result = data[
        data["veg_type"].astype(str).str.lower() == "veg"
    ]

    return result.fillna("").to_dict(orient="records")


# 5. Filter non-vegetarian dishes
@router.get("/filter/non-veg")
def filter_non_veg_dishes():

    data = load_dishes()

    result = data[
        data["veg_type"].astype(str).str.lower() == "nonveg"
    ]

    return result.fillna("").to_dict(orient="records")


# 6. Get dish by ID
@router.get("/{dish_id}")
def get_dish(dish_id: str):

    data = load_dishes()

    result = data[
        data["id"].astype(str) == dish_id
    ]

    if result.empty:
        raise HTTPException(
            status_code=404,
            detail="Dish not found"
        )

    return result.iloc[0].fillna("").to_dict()