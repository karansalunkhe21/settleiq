# scripts/ingest_stripe.py
# ─────────────────────────────────────────────────────────────
# WHAT THIS SCRIPT DOES:
# 1. Connects to Stripe API using your secret key
# 2. Fetches all test payment charges you've created
# 3. Saves them as a JSON file inside your data/ folder
# This simulates what a data engineer does every morning —
# pulling yesterday's transactions from the payments processor
# ─────────────────────────────────────────────────────────────

import os
import json
import stripe
from datetime import datetime
from dotenv import load_dotenv

# Load your secret keys from the .env file
load_dotenv()

# Tell the Stripe library to use your key
stripe.api_key = os.getenv("STRIPE_SECRET_KEY")

def fetch_stripe_charges():
    """
    Fetch all charges from Stripe test account.
    Returns a list of cleaned payment records.
    """
    print("Connecting to Stripe API...")
    charges = []

    # Stripe returns data in pages of 100 — this loop
    # keeps fetching until it has everything
    response = stripe.Charge.list(limit=100)

    for charge in response.data:
        # Extract only the fields we care about
        # and rename them to be clear and consistent
        record = {
            "charge_id":      charge.id,
            "amount":         charge.amount / 100,  # Stripe stores in cents
            "currency":       charge.currency.upper(),
            "status":         charge.status,
            "paid":           charge.paid,
            "refunded":       charge.refunded,
            "payment_method": charge.payment_method_details.type
                              if charge.payment_method_details else "unknown",
            "description":    charge.description or "no description",
            "failure_code":   charge.failure_code or "none",
            "created_at":     datetime.utcfromtimestamp(
                                  charge.created).strftime("%Y-%m-%d %H:%M:%S"),
            "ingested_at":    datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
        }
        charges.append(record)

    print(f"Fetched {len(charges)} charges from Stripe")
    return charges

def save_to_file(records):
    """
    Save the records as a JSON file in the data/ folder.
    File is named with today's date so each day's data
    is stored separately — same pattern as a real data lake.
    """
    today     = datetime.utcnow().strftime("%Y-%m-%d")
    folder    = "data/stripe"
    filename  = f"{folder}/charges_{today}.json"

    # Create the folder if it doesn't exist yet
    os.makedirs(folder, exist_ok=True)

    with open(filename, "w") as f:
        json.dump(records, f, indent=2)

    print(f"Saved {len(records)} records to {filename}")
    return filename

if __name__ == "__main__":
    # This block runs when you execute the script directly
    # Step 1: fetch from API
    charges = fetch_stripe_charges()

    # Step 2: save locally
    if charges:
        save_to_file(charges)
    else:
        print("No charges found. Create some test charges in Stripe dashboard first.")
        print("Go to: https://dashboard.stripe.com/test/payments")