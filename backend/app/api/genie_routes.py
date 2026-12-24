import os
import re
from typing import Literal

import requests
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import current_user
from app.api.commerce_routes import dish_by_id, cart_snapshot
from app.services.data_loader import load_dishes


router = APIRouter(prefix="/api/genie", tags=["Genie AI"])

GOOGLE_TRANSLATE_LANGUAGES = {
    "as": "as",
    "bn": "bn",
    "brx": "brx",
    "doi": "doi",
    "gu": "gu",
    "hi": "hi",
    "kn": "kn",
    "ks": "ks",
    "kok": "kok",
    "mai": "mai",
    "ml": "ml",
    "mni": "mni",
    "mr": "mr",
    "ne": "ne",
    "or": "or",
    "pa": "pa",
    "sa": "sa",
    "sat": "sat",
    "sd": "sd",
    "ta": "ta",
    "te": "te",
    "ur": "ur",
    "en": "en",
}


class ChatRequest(BaseModel):
    text: str
    language: Literal["english", "hinglish"] = "english"


class TranslationRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    source_language: str
    target_language: str


@router.post("/translate")
def translate_for_speech(payload: TranslationRequest, user: User = Depends(current_user)):
    source = GOOGLE_TRANSLATE_LANGUAGES.get(payload.source_language)
    target = GOOGLE_TRANSLATE_LANGUAGES.get(payload.target_language)
    if not source or not target:
        raise HTTPException(status_code=422, detail="Unsupported translation language")
    if source == target:
        return {"translated_text": payload.text, "source_language": source, "target_language": target}

    api_key = os.getenv("GOOGLE_TRANSLATE_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=503, detail="Google Cloud Translation is not configured")
    try:
        response = requests.post(
            "https://translation.googleapis.com/language/translate/v2",
            headers={"X-Goog-Api-Key": api_key},
            json={
                "q": payload.text,
                "source": source,
                "target": target,
                "format": "text",
            },
            timeout=10,
        )
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail="Could not reach Google Cloud Translation") from exc
    if not response.ok:
        raise HTTPException(status_code=502, detail="Google Cloud Translation rejected this language or request")
    try:
        translated_text = response.json()["data"]["translations"][0]["translatedText"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="Google Cloud Translation returned an invalid response") from exc
    return {
        "translated_text": translated_text,
        "source_language": source,
        "target_language": target,
    }


@router.post("/chat")
def chat(payload: ChatRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    text = payload.text.strip()
    lower = text.lower()
    hinglish = payload.language == "hinglish"
    declared_allergens = [x for x in user.allergens.split(";") if x]
    budget_match = re.search(r"(?:under|below|budget|ke andar|tak)\s*[₹rs.]?\s*(\d+)", lower)
    if not budget_match:
        budget_match = re.search(r"(\d+)\s*(?:ke andar|tak)", lower)

    if lower in {"yes", "confirm", "place the order", "yes place the order", "haan", "haan confirm", "order place karo"}:
        return {
            "message": (
                "Pehle order preview karein; phir confirmation ke saath order place karein."
                if hinglish else
                "Please preview the order first. Then use the returned confirmation ID to place it."
            ),
            "action": "preview_required",
        }
    if not budget_match and re.search(r"something nice|surprise me|recommend|mujhe kuch|kuch khane|suggest karo", lower):
        return {
            "message": (
                "Aapko veg, egg, Jain ya non-veg mein kya pasand hai, aur budget kitna hai?"
                if hinglish else
                "Would you prefer vegetarian, eggetarian, Jain or non-vegetarian food, and what is your maximum budget?"
            ),
            "clarifying_question": True,
        }

    budget = int(budget_match.group(1)) if budget_match else int(user.budget)
    spice_match = re.search(r"(spicy|hot|teekha|masaledar)", lower)
    spice_level = 5 if spice_match else 5
    requested_diet = user.diet
    if re.search(r"\b(jain)\b", lower):
        requested_diet = "jain"
    elif re.search(r"\b(eggetarian|egg)\b", lower):
        requested_diet = "egg"
    elif re.search(r"\b(non.?veg|chicken|meat)\b", lower):
        requested_diet = "nonveg"
    elif re.search(r"\b(veg|vegetarian|shakahari)\b", lower):
        requested_diet = "veg"

    rows = load_dishes()
    rows = rows[rows["price"] <= budget]
    if spice_match:
        rows = rows[rows["spice_level"] >= 3]
    if requested_diet == "jain":
        rows = rows[(rows["veg_type"] == "veg") & (rows["jain_friendly"] == True)]
    elif requested_diet == "veg":
        rows = rows[rows["veg_type"] == "veg"]
    elif requested_diet in {"egg", "eggetarian"}:
        rows = rows[rows["veg_type"].isin(["veg", "egg"])]

    def safe(row):
        allergens = row.get("allergens", [])
        if isinstance(allergens, list):
            return not set(declared_allergens).intersection([str(x).lower() for x in allergens])
        return not set(declared_allergens).intersection([str(x).lower() for x in str(allergens).split(";")])

    rows = rows[rows.apply(safe, axis=1)]
    items = rows.sort_values(["rating", "price"], ascending=[False, True]).head(5).fillna("").to_dict(orient="records")
    trace = [
        {"tool": "search_preferences", "input": {"diet": requested_diet, "allergens": declared_allergens, "budget": budget}},
        {"tool": "get_menu_candidates", "count": len(items)},
        {"tool": "apply_safety_filters", "violations": 0},
    ]
    return {
        "message": (
            "Aapki preferences ke hisaab se safe options mil gaye."
            if hinglish else
            "I found safe options matching your preferences."
        ),
        "recommendations": items,
        "tool_trace": trace,
        "next_step": "Choose dishes, then preview your cart before confirmation.",
    }
