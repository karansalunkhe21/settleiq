# scripts/ingest_fx_rates.py
# ─────────────────────────────────────────────────────────────
# WHAT THIS SCRIPT DOES:
# 1. Connects to Open Exchange Rates API
# 2. Fetches today's live currency rates vs USD
#    e.g. 1 USD = 0.88 EUR, 1 USD = 0.79 GBP etc.
# 3. Saves them as a JSON file in data/fx_rates/
#
# WHY WE NEED THIS:
# Our Stripe payments come in multiple currencies —
# USD, GBP, EUR, SGD. To compare them fairly we need
# to convert everything to one currency (USD).
# This script gives us the exchange rate for that conversion.
# ─────────────────────────────────────────────────────────────

import os
import json
import requests
from datetime import datetime
from dotenv import load_dotenv

# Load API keys from .env file
load_dotenv()

APP_ID   = os.getenv("OPENEXCHANGERATES_APP_ID")
BASE_URL = "https://openexchangerates.org/api"

# These are the currencies our Stripe payments use
# We only fetch rates we actually need
CURRENCIES = ["EUR", "GBP", "SGD", "JPY", "CAD", "AUD","INR"]

def fetch_fx_rates():
    """
    Fetch latest exchange rates from Open Exchange Rates.
    Free tier always uses USD as the base currency.
    Returns a list — one record per currency pair.
    """
    print("Connecting to Open Exchange Rates API...")

    # Build the API URL with our App ID and currencies
    url    = f"{BASE_URL}/latest.json"
    params = {
        "app_id":  APP_ID,
        "symbols": ",".join(CURRENCIES),  # only fetch what we need
    }

    # Make the HTTP request
    response = requests.get(url, params=params)

    # If something went wrong this will raise an error immediately
    response.raise_for_status()

    # Parse the JSON response
    data = response.json()

    # The API returns one big object — we split it into
    # one record per currency so it's easier to query later
    today   = datetime.utcnow().strftime("%Y-%m-%d")
    records = []

    for currency, rate in data["rates"].items():
        record = {
            "base_currency":   "USD",      # always USD on free tier
            "target_currency": currency,
            "rate":            rate,        # 1 USD = rate x target currency
            "rate_date":       today,
            "ingested_at":     datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
        }
        records.append(record)

    print(f"Fetched {len(records)} exchange rates")
    print(f"Sample: 1 USD = {data['rates'].get('GBP', 'N/A')} GBP")
    print(f"Sample: 1 USD = {data['rates'].get('EUR', 'N/A')} EUR")
    return records

def save_to_file(records):
    """
    Save exchange rates as JSON in data/fx_rates/
    Named by date — same pattern as our Stripe data.
    """
    today    = datetime.utcnow().strftime("%Y-%m-%d")
    folder   = "data/fx_rates"
    filename = f"{folder}/rates_{today}.json"

    os.makedirs(folder, exist_ok=True)

    with open(filename, "w") as f:
        json.dump(records, f, indent=2)

    print(f"Saved {len(records)} rates to {filename}")
    return filename

if __name__ == "__main__":
    # Fetch from API
    rates = fetch_fx_rates()

    # Save locally
    if rates:
        save_to_file(rates)
    else:
        print("No rates returned — check your App ID in .env")