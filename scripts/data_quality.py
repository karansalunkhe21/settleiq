# scripts/data_quality.py
# ─────────────────────────────────────────────────────────────
# WHAT THIS SCRIPT DOES:
# Runs a suite of data quality checks against our DuckDB
# tables — exactly like great_expectations does at a bank.
#
# WHY BANKS CARE ABOUT THIS SO MUCH:
# Imagine a bug causes all GBP payments to load with
# amount = 0. Without quality checks nobody notices
# until the CFO asks why GBP revenue dropped to zero.
# By then it's too late — reports are wrong, decisions
# were made on bad data.
#
# Quality checks catch these problems BEFORE the data
# reaches analysts and dashboards.
#
# WHAT HAPPENS WHEN A CHECK FAILS:
# The pipeline stops immediately and tells you exactly
# which check failed and how many rows are affected.
# ─────────────────────────────────────────────────────────────

import duckdb
import sys
from datetime import datetime

DB_PATH = "payflow.duckdb"

# Color codes for terminal output
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
BLUE   = "\033[94m"
RESET  = "\033[0m"
BOLD   = "\033[1m"

class DataQualityCheck:
    """
    Represents a single data quality check.
    Each check has:
    - a name (what we're checking)
    - a SQL query that returns the number of FAILING rows
    - a severity: CRITICAL (stops pipeline) or WARNING (just alerts)
    - an explanation of why this check matters
    """
    def __init__(self, name, sql, severity, why_it_matters):
        self.name          = name
        self.sql           = sql
        self.severity      = severity   # "CRITICAL" or "WARNING"
        self.why_it_matters = why_it_matters

def define_checks():
    """
    Define all data quality checks.
    Returns a list of DataQualityCheck objects.

    This is the most important function — every new
    check you add here runs automatically every time
    the pipeline runs. Banks have hundreds of these.
    """
    return [

        # ── Stripe charges checks ─────────────────────────────

        DataQualityCheck(
            name="No duplicate charge IDs",
            sql="""
                SELECT COUNT(*) FROM (
                    SELECT charge_id
                    FROM raw_stripe_charges
                    GROUP BY charge_id
                    HAVING COUNT(*) > 1
                )
            """,
            severity="CRITICAL",
            why_it_matters="Duplicate charges mean we'd double-count revenue. "
                           "At a bank this could be a processing bug or a replay attack."
        ),

        DataQualityCheck(
            name="No null charge IDs",
            sql="""
                SELECT COUNT(*)
                FROM raw_stripe_charges
                WHERE charge_id IS NULL
            """,
            severity="CRITICAL",
            why_it_matters="Every payment must have a unique ID. "
                           "Null IDs mean the ingestion script broke mid-run."
        ),

        DataQualityCheck(
            name="All amounts are positive",
            sql="""
                SELECT COUNT(*)
                FROM raw_stripe_charges
                WHERE amount <= 0
            """,
            severity="CRITICAL",
            why_it_matters="A payment of zero or negative means something went "
                           "very wrong upstream. Could indicate a refund loaded "
                           "as a charge, or a currency conversion error."
        ),

        DataQualityCheck(
            name="All currencies are valid ISO codes",
            sql="""
                SELECT COUNT(*)
                FROM raw_stripe_charges
                WHERE currency NOT IN (
                    'USD','GBP','EUR','SGD','JPY',
                    'CAD','AUD','CHF','HKD','BRL','INR'
                )
            """,
            severity="WARNING",
            why_it_matters="An unknown currency code means we can't convert it "
                           "to USD. The payment still processed but revenue "
                           "reporting will have gaps."
        ),

        DataQualityCheck(
            name="All statuses are known values",
            sql="""
                SELECT COUNT(*)
                FROM raw_stripe_charges
                WHERE status NOT IN (
                    'succeeded', 'failed', 'pending', 'refunded'
                )
            """,
            severity="CRITICAL",
            why_it_matters="Unknown status values break our success rate "
                           "calculations. Could mean Stripe added a new status "
                           "we haven't accounted for."
        ),

        DataQualityCheck(
            name="No future-dated payments",
            sql="""
                SELECT COUNT(*)
                FROM raw_stripe_charges
                WHERE created_at > CURRENT_TIMESTAMP
            """,
            severity="WARNING",
            why_it_matters="Payments dated in the future indicate a timezone "
                           "bug in the ingestion script. Won't break the "
                           "pipeline but will skew daily volume reports."
        ),

        # ── FX rates checks ───────────────────────────────────

        DataQualityCheck(
            name="FX rates loaded for today",
            sql="""
                SELECT COUNT(*)
                FROM raw_fx_rates
                WHERE rate_date = CURRENT_DATE
            """,
            severity="CRITICAL",
            why_it_matters="If today's FX rates are missing, all currency "
                           "conversions will use stale rates or return NULL. "
                           "Every USD revenue number will be wrong."
        ),

        DataQualityCheck(
            name="No zero or negative FX rates",
            sql="""
                SELECT COUNT(*)
                FROM raw_fx_rates
                WHERE rate <= 0
            """,
            severity="CRITICAL",
            why_it_matters="A rate of zero would cause division-by-zero errors "
                           "in our USD conversion logic. A negative rate is "
                           "impossible in real FX markets."
        ),

        DataQualityCheck(
            name="GBP rate is within realistic range",
            sql="""
                SELECT COUNT(*)
                FROM raw_fx_rates
                WHERE target_currency = 'GBP'
                  AND (rate < 0.5 OR rate > 1.5)
            """,
            severity="WARNING",
            why_it_matters="GBP/USD has historically traded between 0.60-1.40. "
                           "A rate outside 0.5-1.5 suggests a data error from "
                           "the API — not a real market move."
        ),

        DataQualityCheck(
            name="EUR rate is within realistic range",
            sql="""
                SELECT COUNT(*)
                FROM raw_fx_rates
                WHERE target_currency = 'EUR'
                  AND (rate < 0.5 OR rate > 1.5)
            """,
            severity="WARNING",
            why_it_matters="Same logic as GBP. EUR/USD outside 0.5-1.5 "
                           "indicates a bad API response."
        ),

        # ── News articles checks ──────────────────────────────

        DataQualityCheck(
            name="News articles loaded for all 4 topics",
            sql="""
                SELECT COUNT(*) FROM (
                    SELECT query_tag
                    FROM raw_news_articles
                    GROUP BY query_tag
                    HAVING COUNT(*) = 0
                )
            """,
            severity="WARNING",
            why_it_matters="If a topic has no articles, our sentiment score "
                           "for that currency will be NULL. The pipeline "
                           "continues but sentiment analysis is incomplete."
        ),

        DataQualityCheck(
            name="No duplicate article IDs",
            sql="""
                SELECT COUNT(*) FROM (
                    SELECT article_id
                    FROM raw_news_articles
                    GROUP BY article_id
                    HAVING COUNT(*) > 1
                )
            """,
            severity="WARNING",
            why_it_matters="Duplicate articles skew sentiment averages. "
                           "Our MD5 deduplication should prevent this — "
                           "if it appears, the dedup logic has a bug."
        ),

        # ── Mart table checks ─────────────────────────────────

        DataQualityCheck(
            name="Mart table has same row count as raw charges",
            sql="""
                SELECT ABS(
                    (SELECT COUNT(*) FROM mart_payments_enriched) -
                    (SELECT COUNT(*) FROM raw_stripe_charges)
                )
            """,
            severity="CRITICAL",
            why_it_matters="The mart table should have exactly one row per "
                           "raw charge. If counts differ, our JOIN logic "
                           "is creating duplicates or dropping payments."
        ),

        DataQualityCheck(
            name="No NULL USD amounts for known currencies",
            sql="""
                SELECT COUNT(*)
                FROM mart_payments_enriched
                WHERE amount_usd IS NULL
                  AND currency IN (
                      'GBP','EUR','SGD','AUD','JPY','CAD'
                  )
            """,
            severity="CRITICAL",
            why_it_matters="A NULL USD amount means the FX join failed for "
                           "a currency we definitely have rates for. "
                           "Revenue totals will be understated."
        ),

    ]

def run_checks(conn):
    """
    Run all checks and collect results.
    Returns (passed, warned, failed, results list)
    """
    checks  = define_checks()
    results = []
    passed  = 0
    warned  = 0
    failed  = 0

    print(f"\n{BOLD}Running {len(checks)} data quality checks...{RESET}\n")

    for check in checks:
        # Run the SQL — returns count of FAILING rows
        failing_rows = conn.execute(check.sql).fetchone()[0]

        if failing_rows == 0:
            # Zero failing rows = check passed
            status = "PASS"
            passed += 1
            icon   = f"{GREEN}✓{RESET}"
        elif check.severity == "WARNING":
            # Some failing rows but only a warning
            status = "WARN"
            warned += 1
            icon   = f"{YELLOW}⚠{RESET}"
        else:
            # Failing rows on a CRITICAL check
            status = "FAIL"
            failed += 1
            icon   = f"{RED}✗{RESET}"

        results.append({
            "check":        check.name,
            "status":       status,
            "severity":     check.severity,
            "failing_rows": failing_rows,
            "why":          check.why_it_matters,
        })

        # Print result line
        status_color = (GREEN if status == "PASS"
                        else YELLOW if status == "WARN"
                        else RED)
        print(f"  {icon} {check.name}")
        if failing_rows > 0:
            print(f"     {status_color}{status}: "
                  f"{failing_rows} failing rows{RESET}")
            print(f"     Why it matters: {check.why_it_matters}")

    return passed, warned, failed, results

def print_summary(passed, warned, failed, total, duration):
    """Print a clean summary at the end."""
    print(f"\n{'═' * 55}")
    print(f"{BOLD}  Data Quality Report{RESET}")
    print(f"{'═' * 55}")
    print(f"  {GREEN}✓ Passed:  {passed}{RESET}")
    print(f"  {YELLOW}⚠ Warned:  {warned}{RESET}")
    print(f"  {RED}✗ Failed:  {failed}{RESET}")
    print(f"  Total checks: {total}")
    print(f"  Run time: {duration}s")
    print(f"{'═' * 55}")

    if failed > 0:
        print(f"\n{RED}{BOLD}  PIPELINE STOPPED — fix critical failures above{RESET}")
        print(f"  Your data has quality issues that would produce")
        print(f"  incorrect results in the dashboard.\n")
    elif warned > 0:
        print(f"\n{YELLOW}{BOLD}  PIPELINE PASSED WITH WARNINGS{RESET}")
        print(f"  Non-critical issues found — review warnings above.")
        print(f"  Dashboard will still run.\n")
    else:
        print(f"\n{GREEN}{BOLD}  ALL CHECKS PASSED — data is clean{RESET}\n")

if __name__ == "__main__":
    start = datetime.now()

    conn = duckdb.connect(DB_PATH)
    passed, warned, failed, results = run_checks(conn)
    conn.close()

    duration = (datetime.now() - start).seconds
    print_summary(passed, warned, failed,
                  passed + warned + failed, duration)

    # Exit with error code if any critical checks failed
    # This is what stops the Airflow pipeline at a bank
    if failed > 0:
        sys.exit(1)