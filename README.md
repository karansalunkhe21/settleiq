# SettleIQ — Real-Time Payments Intelligence Pipeline

> An end-to-end data engineering project that ingests live payment 
> transactions, foreign exchange rates, and financial news — joins 
> them together in a local data warehouse, runs automated data 
> quality checks, and produces a visual analytics dashboard.

---

## What This Project Does

Every time the pipeline runs it:

1. Pulls real payment transactions from **Stripe API**
2. Fetches live currency exchange rates from **Open Exchange Rates API**
3. Fetches financial news headlines from **NewsAPI**
4. Loads all 3 sources into **DuckDB** (local data warehouse)
5. Joins them into a single enriched table using **SQL**
6. Runs **14 automated data quality checks** to catch bad data
7. Produces a **4-chart visual dashboard** with real insights

This replicates the core data pipeline architecture used at 
fintech companies like Wise, Revolut, and Stripe — and mirrors 
the data engineering patterns used at large banks for payment 
processing, FX risk, and market intelligence.

---

## Architecture
Stripe API          →  scripts/ingest_stripe.py    →  data/stripe/
Open Exchange Rates →  scripts/ingest_fx_rates.py  →  data/fx_rates/
NewsAPI             →  scripts/ingest_news.py       →  data/news/
↓
scripts/load_to_duckdb.py
(loads + joins all 3 sources)
↓
payflow.duckdb
(local data warehouse)
↓
scripts/data_quality.py
(14 automated checks)
↓
scripts/query.py + scripts/dashboard.py
(SQL analysis + visual charts)

---

## Tech Stack

| Layer | Tool | Why |
|---|---|---|
| Data sources | Stripe, Open Exchange Rates, NewsAPI | Real financial APIs |
| Language | Python 3.10+ | Industry standard for data engineering |
| Data warehouse | DuckDB | Local BigQuery equivalent — same SQL |
| Transformations | SQL (raw → mart layer) | Same pattern as dbt at production companies |
| Data quality | Custom checks (14 rules) | Mirrors great_expectations used at banks |
| Visualisation | Matplotlib | Charts built from real warehouse data |
| Version control | Git + GitHub | Standard engineering workflow |

---

## Real-World Insight This Pipeline Answers

> *"On days when financial news sentiment is negative, 
> do payment failure rates increase?"*

This question requires all 3 APIs:
- **Stripe** for the payment outcomes
- **Open Exchange Rates** to normalise every payment to USD
- **NewsAPI** to score the sentiment of financial headlines that day

---

## Project Structure
settleiq/
├── run_pipeline.py           ← run this to execute everything
├── requirements.txt          ← all dependencies
├── scripts/
│   ├── ingest_stripe.py      ← Stripe API ingestion
│   ├── ingest_fx_rates.py    ← FX rates ingestion
│   ├── ingest_news.py        ← NewsAPI ingestion
│   ├── load_to_duckdb.py     ← loads + joins all 3 sources
│   ├── data_quality.py       ← 14 automated quality checks
│   ├── query.py              ← SQL analyst queries
│   └── dashboard.py          ← visual dashboard
└── data/                     ← raw JSON files (gitignored)
└── dashboard.png         ← latest dashboard output

---

## How To Run It

**1. Clone the repo:**
```bash
git clone https://github.com/karansalunkhe21/settleiq.git
cd settleiq
```

**2. Create virtual environment:**
```bash
python3 -m venv venv
source venv/bin/activate
```

**3. Install dependencies:**
```bash
pip install -r requirements.txt
```

**4. Add your API keys — create a `.env` file:**
STRIPE_SECRET_KEY=sk_test_your_key_here
OPENEXCHANGERATES_APP_ID=your_app_id_here
NEWSAPI_KEY=your_key_here

**5. Run the full pipeline:**
```bash
python3 run_pipeline.py
```

That's it. The entire pipeline runs in one command.

---

## Data Quality Checks

The pipeline runs 14 automated checks before producing 
any output. If a critical check fails the pipeline stops 
immediately — bad data never reaches the dashboard.

| Check | Severity |
|---|---|
| No duplicate charge IDs | Critical |
| All amounts are positive | Critical |
| All currencies are valid ISO codes | Warning |
| FX rates loaded for today | Critical |
| No zero or negative FX rates | Critical |
| GBP rate within realistic range | Warning |
| Mart table row count matches raw | Critical |
| No NULL USD amounts for known currencies | Critical |
| + 6 more checks | Critical / Warning |

---

## Dashboard

The pipeline produces a 4-chart dashboard saved to 
`data/dashboard.png`:

- **Revenue by currency** — total USD-equivalent earnings per currency
- **FX conversion impact** — which currencies gained/lost value in conversion
- **News sentiment** — positive vs negative headlines per financial topic
- **Payment scatter plot** — local amount vs USD value per transaction

---

## API Keys Required

| API | Free Tier | Sign Up |
|---|---|---|
| Stripe | Unlimited test transactions | dashboard.stripe.com/register |
| Open Exchange Rates | 1,000 calls/month | openexchangerates.org/signup/free |
| NewsAPI | 100 calls/day | newsapi.org/register |

---

## What's Next

- [ ] Add **dbt** for proper SQL model lineage and documentation
- [ ] Add **Apache Airflow** to schedule daily runs automatically
- [ ] Move to **GCP** — BigQuery + Cloud Storage + Looker Studio
- [ ] Add **Kafka** for real-time streaming simulation

---

*Built as a portfolio project to demonstrate end-to-end 
data engineering skills — ingestion, warehousing, transformation, 
quality, and visualisation — using real APIs and production patterns.*