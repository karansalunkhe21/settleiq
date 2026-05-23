# scripts/dashboard.py
# ─────────────────────────────────────────────────────────────
# WHAT THIS SCRIPT DOES:
# Reads from our DuckDB database and creates a visual
# dashboard with 4 charts — one per query we just ran.
#
# This is what a data analyst does after the engineer
# builds the pipeline — turns numbers into visual insights.
# ─────────────────────────────────────────────────────────────

import duckdb
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from datetime import datetime

DB_PATH = "payflow.duckdb"

def fetch_data(conn):
    """Fetch all data needed for the 4 charts."""

    # Chart 1: Revenue by currency
    revenue = conn.execute("""
        SELECT
            currency,
            ROUND(SUM(amount_usd), 2) AS total_usd,
            COUNT(*)                  AS payment_count
        FROM mart_payments_enriched
        WHERE status = 'succeeded'
        GROUP BY currency
        ORDER BY total_usd DESC
    """).fetchdf()

    # Chart 2: FX impact per currency
    fx_impact = conn.execute("""
        SELECT
            currency,
            ROUND(AVG(fx_rate), 4)   AS fx_rate,
            ROUND(
                (SUM(amount_usd) - SUM(amount_local))
                / NULLIF(SUM(amount_local), 0) * 100
            , 2)                     AS fx_impact_pct
        FROM mart_payments_enriched
        WHERE status   = 'succeeded'
          AND currency != 'USD'
        GROUP BY currency
        ORDER BY fx_impact_pct DESC
    """).fetchdf()

    # Chart 3: News sentiment by topic
    sentiment = conn.execute("""
        SELECT
            query_tag,
            SUM(CASE WHEN sentiment_label = 'positive'
                THEN 1 ELSE 0 END)  AS positive,
            SUM(CASE WHEN sentiment_label = 'negative'
                THEN 1 ELSE 0 END)  AS negative,
            SUM(CASE WHEN sentiment_label = 'neutral'
                THEN 1 ELSE 0 END)  AS neutral,
            ROUND(AVG(sentiment_score), 2) AS avg_sentiment
        FROM raw_news_articles
        GROUP BY query_tag
        ORDER BY avg_sentiment DESC
    """).fetchdf()

    # Chart 4: Payment amount breakdown
    payments = conn.execute("""
        SELECT
            charge_id,
            currency,
            amount_local,
            ROUND(amount_usd, 2) AS amount_usd,
            fx_rate,
            news_context
        FROM mart_payments_enriched
        WHERE status = 'succeeded'
        ORDER BY amount_usd DESC
    """).fetchdf()

    return revenue, fx_impact, sentiment, payments

def build_dashboard(revenue, fx_impact, sentiment, payments):
    """Build a 2x2 dashboard with 4 charts."""

    # Set up the figure — 2 rows, 2 columns
    fig = plt.figure(figsize=(14, 10))
    fig.patch.set_facecolor("#f8f9fa")

    gs = gridspec.GridSpec(2, 2, figure=fig,
                           hspace=0.45, wspace=0.35)

    ax1 = fig.add_subplot(gs[0, 0])  # top left
    ax2 = fig.add_subplot(gs[0, 1])  # top right
    ax3 = fig.add_subplot(gs[1, 0])  # bottom left
    ax4 = fig.add_subplot(gs[1, 1])  # bottom right

    # Color palette
    COLORS     = ["#6366f1","#a78bfa","#38bdf8","#34d399","#fb923c"]
    POS_COLOR  = "#22c55e"
    NEG_COLOR  = "#ef4444"
    NEU_COLOR  = "#94a3b8"

    # ── Chart 1: Revenue by currency (bar chart) ──────────────
    ax1.set_facecolor("white")
    bars = ax1.bar(
        revenue["currency"],
        revenue["total_usd"],
        color=COLORS[:len(revenue)],
        width=0.5,
        edgecolor="none"
    )
    # Add value labels on top of each bar
    for bar, val in zip(bars, revenue["total_usd"]):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 2,
            f"${val:.0f}",
            ha="center", va="bottom",
            fontsize=9, fontweight="bold",
            color="#374151"
        )
    ax1.set_title("Total Revenue by Currency (USD)",
                  fontsize=12, fontweight="bold",
                  color="#111827", pad=12)
    ax1.set_ylabel("USD Amount", fontsize=10, color="#6b7280")
    ax1.set_xlabel("Currency",   fontsize=10, color="#6b7280")
    ax1.spines[["top","right"]].set_visible(False)
    ax1.tick_params(colors="#6b7280")
    ax1.set_ylim(0, revenue["total_usd"].max() * 1.2)

    # ── Chart 2: FX impact % per currency (horizontal bar) ────
    ax2.set_facecolor("white")
    colors_fx = [POS_COLOR if v >= 0 else NEG_COLOR
                 for v in fx_impact["fx_impact_pct"]]
    bars2 = ax2.barh(
        fx_impact["currency"],
        fx_impact["fx_impact_pct"],
        color=colors_fx,
        height=0.5,
        edgecolor="none"
    )
    # Add value labels
    for bar, val in zip(bars2, fx_impact["fx_impact_pct"]):
        xpos = val + 0.5 if val >= 0 else val - 0.5
        ax2.text(
            xpos,
            bar.get_y() + bar.get_height() / 2,
            f"{val:+.1f}%",
            ha="left" if val >= 0 else "right",
            va="center",
            fontsize=9, fontweight="bold",
            color="#374151"
        )
    ax2.axvline(x=0, color="#d1d5db", linewidth=1)
    ax2.set_title("FX Conversion Impact per Currency",
                  fontsize=12, fontweight="bold",
                  color="#111827", pad=12)
    ax2.set_xlabel("Impact on USD value (%)",
                   fontsize=10, color="#6b7280")
    ax2.spines[["top","right"]].set_visible(False)
    ax2.tick_params(colors="#6b7280")

    # ── Chart 3: News sentiment stacked bar ───────────────────
    ax3.set_facecolor("white")
    tags  = sentiment["query_tag"].str.replace("_", "\n")
    x     = range(len(tags))
    width = 0.5

    ax3.bar(x, sentiment["positive"], width,
            label="Positive", color=POS_COLOR,
            edgecolor="none")
    ax3.bar(x, sentiment["negative"], width,
            bottom=sentiment["positive"],
            label="Negative", color=NEG_COLOR,
            edgecolor="none")
    ax3.bar(x, sentiment["neutral"], width,
            bottom=sentiment["positive"] + sentiment["negative"],
            label="Neutral", color=NEU_COLOR,
            edgecolor="none")

    ax3.set_xticks(list(x))
    ax3.set_xticklabels(tags, fontsize=8)
    ax3.set_title("News Sentiment by Topic",
                  fontsize=12, fontweight="bold",
                  color="#111827", pad=12)
    ax3.set_ylabel("Article count", fontsize=10, color="#6b7280")
    ax3.legend(fontsize=8, frameon=False)
    ax3.spines[["top","right"]].set_visible(False)
    ax3.tick_params(colors="#6b7280")

    # ── Chart 4: Individual payments scatter plot ─────────────
    ax4.set_facecolor("white")
    currency_colors = {
        "USD": "#6366f1", "GBP": "#a78bfa",
        "EUR": "#38bdf8", "SGD": "#34d399",
        "AUD": "#fb923c"
    }
    for _, row in payments.iterrows():
        color = currency_colors.get(row["currency"], "#94a3b8")
        ax4.scatter(
            row["amount_local"],
            row["amount_usd"],
            color=color,
            s=120,
            zorder=5,
            label=row["currency"]
        )
        # Label each dot with currency
        ax4.annotate(
            f"{row['currency']}\n${row['amount_usd']:.0f}",
            (row["amount_local"], row["amount_usd"]),
            textcoords="offset points",
            xytext=(8, 4),
            fontsize=8,
            color="#374151"
        )

    ax4.set_title("Local Amount vs USD Value per Payment",
                  fontsize=12, fontweight="bold",
                  color="#111827", pad=12)
    ax4.set_xlabel("Local Amount",  fontsize=10, color="#6b7280")
    ax4.set_ylabel("USD Equivalent", fontsize=10, color="#6b7280")
    ax4.spines[["top","right"]].set_visible(False)
    ax4.tick_params(colors="#6b7280")

    # ── Dashboard title & footer ──────────────────────────────
    fig.suptitle(
        "PayFlow Analytics Dashboard",
        fontsize=16, fontweight="bold",
        color="#111827", y=0.98
    )
    fig.text(
        0.5, 0.01,
        f"Data sources: Stripe API · Open Exchange Rates · NewsAPI  "
        f"│  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}  "
        f"│  Database: DuckDB",
        ha="center", fontsize=8, color="#9ca3af"
    )

    # Save and show
    plt.savefig("data/dashboard.png",
                dpi=150, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    print("Dashboard saved to data/dashboard.png")
    plt.show()

if __name__ == "__main__":
    conn = duckdb.connect(DB_PATH)
    revenue, fx_impact, sentiment, payments = fetch_data(conn)
    conn.close()

    build_dashboard(revenue, fx_impact, sentiment, payments)
    print("Done.")