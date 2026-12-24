from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import create_token, current_user, hash_password, verify_password


router = APIRouter(prefix="/api", tags=["Authentication"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    name: str = Field(min_length=1)
    diet: str = "veg"
    allergens: list[str] = []
    city: str = ""
    address: str = ""
    budget: float = 500


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class EvalTokenRequest(BaseModel):
    diet: str
    allergens: list[str] = []
    city: str
    budget: float = 500


class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    diet: Optional[str] = None
    allergens: Optional[list[str]] = None
    city: Optional[str] = None
    address: Optional[str] = None
    budget: Optional[float] = None


def public_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "diet": user.diet,
        "allergens": [x for x in user.allergens.split(";") if x],
        "city": user.city,
        "address": user.address,
        "budget": user.budget,
    }


def validate_diet(diet: str) -> str:
    value = diet.lower()
    if value not in {"veg", "jain", "eggetarian", "egg", "nonveg"}:
        raise HTTPException(status_code=422, detail="diet must be veg, jain, eggetarian or nonveg")
    return "egg" if value == "eggetarian" else value


@router.post("/auth/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=409, detail="Email already registered")
    diet = validate_diet(payload.diet)
    user = User(
        email=payload.email.lower(),
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        diet=diet,
        allergens=";".join(x.strip().lower() for x in payload.allergens),
        city=payload.city,
        address=payload.address,
        budget=max(payload.budget, 0),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"token": create_token(user.id), "user": public_user(user)}


@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    return {"token": create_token(user.id), "user": public_user(user)}


@router.get("/profile")
def get_profile(user: User = Depends(current_user)):
    return public_user(user)


@router.put("/profile")
def update_profile(payload: ProfileUpdate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if payload.name is not None:
        user.name = payload.name.strip()
    if payload.diet is not None:
        user.diet = validate_diet(payload.diet)
    if payload.allergens is not None:
        user.allergens = ";".join(x.strip().lower() for x in payload.allergens)
    if payload.city is not None:
        user.city = payload.city
    if payload.address is not None:
        user.address = payload.address
    if payload.budget is not None:
        user.budget = max(payload.budget, 0)
    db.commit()
    db.refresh(user)
    return public_user(user)


@router.post("/eval/token")
def eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    diet = validate_diet(payload.diet)
    stamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
    email = f"eval-{stamp}@twiggy.local"
    user = User(
        email=email,
        name="Competition Evaluation User",
        password_hash=hash_password("EvalOnly!123"),
        diet=diet,
        allergens=";".join(x.strip().lower() for x in payload.allergens),
        city=payload.city,
        budget=max(payload.budget, 0),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"token": create_token(user.id)}