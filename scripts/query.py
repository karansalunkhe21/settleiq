# scripts/query.py
# ─────────────────────────────────────────────────────────────
# WHAT THIS SCRIPT DOES:
# Runs 4 analyst SQL queries against our DuckDB database
# and prints the results in a readable format.
#
# These are the exact same queries a data analyst at a
# fintech company would run every morning to understand:
# 1. Total revenue by currency in USD
# 2. Payment success rate
# 3. Which currencies earned the most
# 4. News sentiment vs payment performance
# ─────────────────────────────────────────────────────────────

import duckdb

DB_PATH = "payflow.duckdb"

def run_query(conn, title, description, sql):
    """Run a SQL query and print results nicely."""
    print(f"\n{'═' * 60}")
    print(f"  {title}")
    print(f"  {description}")
    print(f"{'═' * 60}")
    print(f"SQL:\n{sql}")
    print(f"\nResults:")
    print("─" * 60)

    result = conn.execute(sql).fetchdf()
    print(result.to_string(index=False))
    print("─" * 60)
    return result

if __name__ == "__main__":
    conn = duckdb.connect(DB_PATH)

    # ── Query 1: Total revenue by currency ───────────────────
    run_query(
        conn,
        title="Revenue by currency (USD equivalent)",
        description="How much did we earn in each currency, normalised to USD?",
        sql="""
        SELECT
            currency,
            COUNT(*)                     AS payment_count,
            SUM(amount_local)            AS total_local,
            ROUND(SUM(amount_usd), 2)    AS total_usd,
            ROUND(AVG(amount_usd), 2)    AS avg_usd_per_payment
        FROM mart_payments_enriched
        WHERE status = 'succeeded'
        GROUP BY currency
        ORDER BY total_usd DESC
        """
    )

    # ── Query 2: Payment success rate ────────────────────────
    run_query(
        conn,
        title="Payment success rate by method",
        description="Which payment methods succeed most often?",
        sql="""
        SELECT
            payment_method,
            COUNT(*)                                      AS total,
            SUM(CASE WHEN status = 'succeeded' THEN 1
                ELSE 0 END)                               AS succeeded,
            ROUND(
                SUM(CASE WHEN status = 'succeeded' THEN 1
                    ELSE 0 END) * 100.0 / COUNT(*), 1
            )                                             AS success_rate_pct
        FROM mart_payments_enriched
        GROUP BY payment_method
        ORDER BY success_rate_pct DESC
        """
    )

    # ── Query 3: FX impact on revenue ────────────────────────
    run_query(
        conn,
        title="FX rate impact — local vs USD value",
        description="How much did currency conversion gain or lose us?",
        sql="""
        SELECT
            currency,
            ROUND(SUM(amount_local), 2)  AS total_local_amount,
            ROUND(SUM(amount_usd), 2)    AS total_usd_amount,
            ROUND(AVG(fx_rate), 4)       AS avg_fx_rate,
            ROUND(
                (SUM(amount_usd) - SUM(amount_local))
                / NULLIF(SUM(amount_local), 0) * 100
            , 2)                         AS fx_impact_pct
        FROM mart_payments_enriched
        WHERE status  = 'succeeded'
          AND currency != 'USD'
        GROUP BY currency
        ORDER BY total_usd_amount DESC
        """
    )

    # ── Query 4: News sentiment summary ──────────────────────
    run_query(
        conn,
        title="News sentiment context",
        description="What is today's financial news saying about currencies?",
        sql="""
        SELECT
            query_tag,
            COUNT(*)                                    AS articles,
            SUM(CASE WHEN sentiment_label = 'positive'
                THEN 1 ELSE 0 END)                      AS positive,
            SUM(CASE WHEN sentiment_label = 'negative'
                THEN 1 ELSE 0 END)                      AS negative,
            SUM(CASE WHEN sentiment_label = 'neutral'
                THEN 1 ELSE 0 END)                      AS neutral,
            ROUND(AVG(sentiment_score), 2)              AS avg_sentiment
        FROM raw_news_articles
        GROUP BY query_tag
        ORDER BY avg_sentiment ASC
        """
    )

    conn.close()