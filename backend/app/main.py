from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from app.api.auth import router as auth_router
from app.api.commerce_routes import router as commerce_router
from app.api.genie_routes import router as genie_router
from app.api.intent_routes import router as intent_router
from app.database import engine
from app.mcp_server import mcp_app
from app.models import Base

# =====================================
# CREATE FASTAPI APPLICATION
# =====================================

app = FastAPI(
    title="Twiggy Genie API",
    description="AI Powered Food Ordering Platform",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)
with engine.begin() as connection:
    order_columns = {column["name"] for column in inspect(connection).get_columns("orders")}
    checkout_columns = {
        "customer_name": "VARCHAR(255) NOT NULL DEFAULT ''",
        "contact_phone": "VARCHAR(30) NOT NULL DEFAULT ''",
        "delivery_address": "TEXT NOT NULL DEFAULT ''",
    }
    for column, definition in checkout_columns.items():
        if column not in order_columns:
            connection.execute(text(f"ALTER TABLE orders ADD COLUMN {column} {definition}"))


# =====================================
# REGISTER ALL API ROUTERS
# =====================================

app.include_router(auth_router)
app.include_router(commerce_router)
app.include_router(genie_router)
app.include_router(intent_router)
app.mount("/mcp", mcp_app)


# =====================================
# ROOT ENDPOINT
# =====================================

@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie AI Food Ordering System",
        "status": "Running",
        "version": "1.0.0"
    }


# =====================================
# HEALTH CHECK
# =====================================

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "Twiggy Genie"
    }