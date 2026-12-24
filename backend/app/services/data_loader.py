import json
from pathlib import Path

import pandas as pd

# Locate backend/data folder
DATA_DIR = Path(__file__).resolve().parents[2] / "data"


# Load dishes CSV
def load_dishes():
    file_path = DATA_DIR / "dishes.csv"
    return pd.read_csv(file_path)


# Load restaurants CSV
def load_restaurants():
    file_path = DATA_DIR / "restaurants.csv"
    return pd.read_csv(file_path)


# Load intents JSON
def load_intents():
    file_path = DATA_DIR / "intents.json"

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


# Load dishes JSON
def load_dishes_json():
    file_path = DATA_DIR / "dishes.json"

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


# Load restaurants JSON
def load_restaurants_json():
    file_path = DATA_DIR / "restaurants.json"

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)