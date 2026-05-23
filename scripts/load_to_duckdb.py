# scripts/load_to_duckdb.py
# ─────────────────────────────────────────────────────────────
# WHAT THIS SCRIPT DOES:
# 1. Creates a local DuckDB database file (payflow.duckdb)
# 2. Loads all 3 JSON files into separate tables
# 3. Creates a joined "mart" table that combines everything
#
# WHY THIS MATTERS:
# Right now our data is in 3 separate JSON files.
# DuckDB turns them into proper database tables we can
# query with SQL — exactly like BigQuery but on your laptop.
#
# THE LAYERS:
# raw_*        → data exactly as it came from the API
# mart_*       → cleaned, joined, business-ready tables
# ─────────────────────────────────────────────────────────────

import os
import json
import duckdb
from datetime import datetime

# This creates a file called payflow.duckdb in your project
# folder. It's your entire local database in one file.
DB_PATH = "payflow.duckdb"

def load_json(filepath):
    """Helper to read a JSON file into a Python list."""
    with open(filepath, "r") as f:
        return json.load(f)

def get_latest_file(folder, prefix):
    """
    Find the most recent data file in a folder.
    This means the script always uses today's data
    without you having to hardcode the filename.
    """
    files = [
        f for f in os.listdir(folder)
        if f.startswith(prefix) and f.endswith(".json")
    ]
    if not files:
        raise FileNotFoundError(
            f"No {prefix}*.json files found in {folder}/")

    # Sort by filename (which includes date) and take latest
    latest = sorted(files)[-1]
    return os.path.join(folder, latest)

def create_tables(conn):
    """
    Create all our database tables.
    DROP IF EXISTS means re-running this script
    always starts fresh with the latest data.
    """
    print("Creating database tables...")

    # ── Raw Stripe charges table ──────────────────────────────
    conn.execute("""
        CREATE OR REPLACE TABLE raw_stripe_charges (
            charge_id      VARCHAR,    -- unique Stripe charge ID
            amount         DOUBLE,     -- amount in original currency
            currency       VARCHAR,    -- USD, GBP, EUR etc.
            status         VARCHAR,    -- succeeded, failed, pending
            paid           BOOLEAN,    -- was it actually paid?
            refunded       BOOLEAN,    -- was it refunded?
            payment_method VARCHAR,    -- card, bank_transfer etc.
            description    VARCHAR,
            failure_code   VARCHAR,    -- reason if it failed
            created_at     TIMESTAMP,
            ingested_at    TIMESTAMP
        )
    """)

    # ── Raw FX rates table ────────────────────────────────────
    conn.execute("""
        CREATE OR REPLACE TABLE raw_fx_rates (
            base_currency   VARCHAR,   -- always USD (free tier)
            target_currency VARCHAR,   -- GBP, EUR, SGD etc.
            rate            DOUBLE,    -- 1 USD = rate x target
            rate_date       DATE,
            ingested_at     TIMESTAMP
        )
    """)

    # ── Raw news articles table ───────────────────────────────
    conn.execute("""
        CREATE OR REPLACE TABLE raw_news_articles (
            article_id      VARCHAR,   -- MD5 hash of URL
            query_tag       VARCHAR,   -- which search found this
            title           VARCHAR,
            description     VARCHAR,
            source          VARCHAR,
            published_at    TIMESTAMP,
            sentiment_score INTEGER,   -- positive=1, negative=-1, neutral=0
            sentiment_label VARCHAR,   -- positive/negative/neutral
            ingested_at     TIMESTAMP
        )
    """)

    print("  ✓ Created raw_stripe_charges")
    print("  ✓ Created raw_fx_rates")
    print("  ✓ Created raw_news_articles")

def load_data(conn):
    """
    Load JSON files into DuckDB tables.
    DuckDB can read JSON directly — no pandas needed.
    """
    print("\nLoading data into tables...")

    # ── Load Stripe charges ───────────────────────────────────
    stripe_file = get_latest_file("data/stripe", "charges_")
    stripe_data = load_json(stripe_file)

    for record in stripe_data:
        conn.execute("""
            INSERT INTO raw_stripe_charges VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
        """, [
            record["charge_id"],
            record["amount"],
            record["currency"],
            record["status"],
            record["paid"],
            record["refunded"],
            record["payment_method"],
            record["description"],
            record["failure_code"],
            record["created_at"],
            record["ingested_at"],
        ])

    stripe_count = conn.execute(
        "SELECT COUNT(*) FROM raw_stripe_charges"
    ).fetchone()[0]
    print(f"  ✓ Loaded {stripe_count} Stripe charges")

    # ── Load FX rates ─────────────────────────────────────────
    fx_file = get_latest_file("data/fx_rates", "rates_")
    fx_data = load_json(fx_file)

    for record in fx_data:
        conn.execute("""
            INSERT INTO raw_fx_rates VALUES (?, ?, ?, ?, ?)
        """, [
            record["base_currency"],
            record["target_currency"],
            record["rate"],
            record["rate_date"],
            record["ingested_at"],
        ])

    fx_count = conn.execute(
        "SELECT COUNT(*) FROM raw_fx_rates"
    ).fetchone()[0]
    print(f"  ✓ Loaded {fx_count} FX rates")

    # Add USD→USD rate manually (1:1, no conversion needed)
    conn.execute("""
        INSERT INTO raw_fx_rates VALUES ('USD', 'USD', 1.0, CURRENT_DATE, CURRENT_TIMESTAMP)
    """)
    print("  ✓ Added USD base rate (1.0)")

    # ── Load news articles ────────────────────────────────────
    news_file = get_latest_file("data/news", "articles_")
    news_data = load_json(news_file)

    for record in news_data:
        conn.execute("""
            INSERT INTO raw_news_articles VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
        """, [
            record["article_id"],
            record["query_tag"],
            record["title"],
            record["description"],
            record["source"],
            record["published_at"],
            record["sentiment_score"],
            record["sentiment_label"],
            record["ingested_at"],
        ])

    news_count = conn.execute(
        "SELECT COUNT(*) FROM raw_news_articles"
    ).fetchone()[0]
    print(f"  ✓ Loaded {news_count} news articles")

def create_mart(conn):
    """
    Create the mart table — this is the most important step.

    This joins all 3 sources into one table:
    - Every Stripe payment gets its USD-equivalent value
      by joining to the FX rate for that currency
    - Every payment gets the news sentiment for its
      currency on that day

    This is what analysts actually query.
    This is what appears in the dashboard.
    """
    print("\nBuilding mart table (joining all 3 sources)...")

    conn.execute("""
        CREATE OR REPLACE TABLE mart_payments_enriched AS

        WITH
        -- Step 1: Start with Stripe payments
        payments AS (
            SELECT
                charge_id,
                amount,
                currency,
                status,
                paid,
                payment_method,
                failure_code,
                CAST(created_at AS DATE) AS payment_date,
                created_at
            FROM raw_stripe_charges
        ),

        -- Step 2: Get today's FX rates
        fx AS (
            SELECT
                target_currency AS currency,
                rate,
                rate_date
            FROM raw_fx_rates
        ),

        -- Step 3: Summarise news sentiment per topic per day
        news_summary AS (
            SELECT
                DATE(published_at)       AS news_date,
                query_tag,
                AVG(sentiment_score)     AS avg_sentiment,
                COUNT(*)                 AS article_count,
                SUM(CASE WHEN sentiment_label = 'positive'
                    THEN 1 ELSE 0 END)   AS positive_count,
                SUM(CASE WHEN sentiment_label = 'negative'
                    THEN 1 ELSE 0 END)   AS negative_count
            FROM raw_news_articles
            GROUP BY 1, 2
        )

        -- Step 4: Join everything together
        SELECT
            p.charge_id,
            p.currency,
            p.amount                             AS amount_local,
            p.status,
            p.payment_method,
            p.failure_code,
            p.payment_date,

            -- USD conversion: divide local amount by FX rate
            -- e.g. £45 GBP ÷ 0.744 = $60.48 USD
            ROUND(p.amount / NULLIF(fx.rate, 0), 2)
                                                 AS amount_usd,
            fx.rate                              AS fx_rate,

            -- General forex news sentiment on payment day
            ns_fx.avg_sentiment                  AS forex_sentiment,
            ns_fx.article_count                  AS forex_articles,

            -- Currency-specific sentiment
            CASE
                WHEN p.currency = 'GBP'
                    THEN ns_gbp.avg_sentiment
                WHEN p.currency = 'EUR'
                    THEN ns_eur.avg_sentiment
                ELSE NULL
            END                                  AS currency_sentiment,

            -- Was this payment on a negative news day?
            CASE
                WHEN ns_fx.avg_sentiment < 0
                    THEN 'negative news day'
                WHEN ns_fx.avg_sentiment > 0
                    THEN 'positive news day'
                ELSE 'neutral news day'
            END                                  AS news_context

        FROM payments p

        -- Join FX rate for this payment's currency
        LEFT JOIN fx
               ON fx.currency = p.currency

        -- Join general forex news
        LEFT JOIN news_summary ns_fx
               ON ns_fx.query_tag = 'forex_general'

        -- Join GBP-specific news
        LEFT JOIN news_summary ns_gbp
               ON ns_gbp.query_tag = 'gbp_news'

        -- Join EUR-specific news
        LEFT JOIN news_summary ns_eur
               ON ns_eur.query_tag = 'eur_news'
    """)

    count = conn.execute(
        "SELECT COUNT(*) FROM mart_payments_enriched"
    ).fetchone()[0]
    print(f"  ✓ Built mart_payments_enriched with {count} rows")

def show_preview(conn):
    """
    Print a preview of the final mart table.
    This is what the dashboard will visualise.
    """
    print("\n── Preview: mart_payments_enriched ──────────────────")
    print(f"{'Currency':<10} {'Amount':>10} {'USD Value':>10} "
          f"{'FX Rate':>10} {'Status':<12} {'News Context'}")
    print("─" * 70)

    rows = conn.execute("""
        SELECT
            currency,
            amount_local,
            amount_usd,
            fx_rate,
            status,
            news_context
        FROM mart_payments_enriched
        ORDER BY amount_usd DESC
    """).fetchall()

    for row in rows:
        currency, amount, usd, rate, status, context = row
        rate_str = f"{rate:.4f}" if rate else "N/A"
        usd_str  = f"${usd:.2f}"  if usd  else "N/A"
        print(f"{currency:<10} {amount:>10.2f} {usd_str:>10} "
              f"{rate_str:>10} {status:<12} {context}")

    print("─" * 70)
    print(f"\nTotal rows: {len(rows)}")

if __name__ == "__main__":
    print(f"Starting PayFlow data load — {datetime.now()}\n")

    # Connect to (or create) the DuckDB database file
    conn = duckdb.connect(DB_PATH)

    # Run all steps in order
    create_tables(conn)
    load_data(conn)
    create_mart(conn)
    show_preview(conn)

    conn.close()
    print(f"\n✓ Database saved to {DB_PATH}")
    print("  Open it anytime with: python3 scripts/query.py")