from __future__ import annotations

import re

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/intents", tags=["AI Intent"])


class IntentRequest(BaseModel):
    text: str


@router.post("/detect")
def detect_intent(payload: IntentRequest):
    text = payload.text.lower()
    result = {
        "text": payload.text,
        "diet": None,
        "allergens": [],
        "budget": None,
        "spicy": False,
        "clarifying": False,
    }
    if "vegetarian" in text or " veg " in f" {text} ":
        result["diet"] = "veg"
    if "jain" in text:
        result["diet"] = "jain"
    if "eggetarian" in text or "eggitarian" in text:
        result["diet"] = "eggetarian"
    if "nonveg" in text or "non-veg" in text:
        result["diet"] = "nonveg"
    for allergen in ("peanut", "peanuts", "shellfish", "dairy", "gluten", "tree_nut"):
        if allergen in text:
            result["allergens"].append("peanut" if allergen == "peanuts" else allergen)
    if "spicy" in text or "hot" in text:
        result["spicy"] = True
    budget = re.search(r"(?:under|below|budget)\s*[₹rs.]?\s*(\d+)", text)
    if budget:
        result["budget"] = int(budget.group(1))
    if "something nice" in text or "surprise me" in text or text.strip() in {"make it two", "change quantity"}:
        result["clarifying"] = True
    return result
