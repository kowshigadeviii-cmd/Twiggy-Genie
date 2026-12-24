from fastapi import APIRouter, HTTPException

from app.services.data_loader import load_restaurants

router = APIRouter(
    prefix="/restaurants",
    tags=["Restaurants"]
)


@router.get("/")
def get_restaurants():
    data = load_restaurants()
    return data.fillna("").to_dict(orient="records")


@router.get("/search")
def search_restaurants(query: str):
    data = load_restaurants()

    result = data[
        data.astype(str).apply(
            lambda row: row.str.contains(
                query, case=False, regex=False
            ).any(),
            axis=1
        )
    ]

    return result.fillna("").to_dict(orient="records")


@router.get("/{restaurant_id}")
def get_restaurant(restaurant_id: str):
    data = load_restaurants()

    result = data[
        data["id"].astype(str) == restaurant_id
    ]

    if result.empty:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    return result.iloc[0].fillna("").to_dict()