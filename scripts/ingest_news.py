# scripts/ingest_news.py
# ─────────────────────────────────────────────────────────────
# WHAT THIS SCRIPT DOES:
# 1. Connects to NewsAPI
# 2. Searches for financial news headlines about
#    currencies we care about — GBP, EUR, forex etc.
# 3. Saves headlines as JSON in data/news/
#
# WHY WE NEED THIS:
# We want to understand WHY exchange rates move.
# If there's negative news about GBP on a given day,
# does the GBP rate drop? Do GBP payments fail more?
# This is the "context" layer on top of our payment data.
# ─────────────────────────────────────────────────────────────

import os
import json
import hashlib
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load API keys from .env file
load_dotenv()

API_KEY  = os.getenv("NEWSAPI_KEY")
BASE_URL = "https://newsapi.org/v2/everything"

# Four searches — each targets a different topic
# we care about for our payment analysis
QUERIES = [
    ("forex_general",    "forex OR currency exchange OR FX rates"),
    ("gbp_news",         "GBP OR British pound OR Bank of England"),
    ("eur_news",         "EUR OR Euro OR European Central Bank"),
    ("payments_fintech", "fintech OR payments OR Stripe OR cross-border"),
]

def fetch_articles(query_tag, query):
    """
    Search NewsAPI for articles matching a query.
    Returns cleaned article records.
    """
    print(f"Fetching news for: {query_tag}...")

    # Only fetch articles from the last 7 days
    # Free tier allows up to 30 days back
    from_date = (datetime.utcnow() - timedelta(days=7)).strftime(
                    "%Y-%m-%dT00:00:00")

    params = {
        "q":        query,
        "language": "en",
        "from":     from_date,
        "sortBy":   "publishedAt",
        "pageSize": 10,        # 10 articles per topic is enough
        "apiKey":   API_KEY,
    }

    response = requests.get(BASE_URL, params=params)
    response.raise_for_status()

    articles = response.json().get("articles", [])
    records  = []

    for article in articles:
        # Create a unique ID from the URL
        # This prevents duplicate articles if we run
        # the script multiple times in the same day
        article_id = hashlib.md5(
                         article["url"].encode()).hexdigest()

        # Simple keyword sentiment scoring
        # Count positive vs negative words in the headline
        title = article.get("title", "").lower()

        positive_words = ["rise", "gain", "surge", "strong",
                          "growth", "recover", "high", "up"]
        negative_words = ["fall", "drop", "weak", "crash",
                          "fear", "low", "concern", "down"]

        positive_count = sum(1 for w in positive_words if w in title)
        negative_count = sum(1 for w in negative_words if w in title)
        sentiment      = positive_count - negative_count

        record = {
            "article_id":       article_id,
            "query_tag":        query_tag,
            "title":            article.get("title", ""),
            "description":      article.get("description", ""),
            "source":           article.get("source", {}).get("name", ""),
            "published_at":     article.get("publishedAt", ""),
            "sentiment_score":  sentiment,
            "sentiment_label":  "positive" if sentiment > 0
                                else "negative" if sentiment < 0
                                else "neutral",
            "ingested_at":      datetime.utcnow().strftime(
                                    "%Y-%m-%d %H:%M:%S"),
        }
        records.append(record)

    print(f"  → Got {len(records)} articles "
          f"({sum(1 for r in records if r['sentiment_label']=='positive')} positive, "
          f"{sum(1 for r in records if r['sentiment_label']=='negative')} negative)")
    return records

def save_to_file(records):
    """
    Save all articles as one JSON file in data/news/
    """
    today    = datetime.utcnow().strftime("%Y-%m-%d")
    folder   = "data/news"
    filename = f"{folder}/articles_{today}.json"

    os.makedirs(folder, exist_ok=True)

    with open(filename, "w") as f:
        json.dump(records, f, indent=2)

    print(f"\nSaved {len(records)} total articles to {filename}")
    return filename

if __name__ == "__main__":
    all_articles = []

    # Run all 4 searches and combine results
    for query_tag, query in QUERIES:
        articles = fetch_articles(query_tag, query)
        all_articles.extend(articles)

    # Save everything to one file
    if all_articles:
        save_to_file(all_articles)
    else:
        print("No articles found — check your API key in .env")