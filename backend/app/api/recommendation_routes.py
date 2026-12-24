from fastapi import APIRouter

from app.services.recommendation import recommend_dishes

router = APIRouter(
    prefix="/recommendations",
    tags=["AI Food Recommendations"]
)


@router.post("/")
def get_recommendations(preferences: dict):

    recommendations = recommend_dishes(
        diet=preferences.get("diet"),
        max_price=preferences.get("max_price"),
        max_spice=preferences.get("max_spice"),
        avoid_allergens=preferences.get("avoid_allergens")
    )

    return {
        "message": "Food recommendations generated successfully",
        "total_results": len(recommendations),
        "recommendations": recommendations[:10]
    }