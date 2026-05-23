# run_pipeline.py
# ─────────────────────────────────────────────────────────────
# WHAT THIS SCRIPT DOES:
# Runs the entire PayFlow pipeline in the correct order
# with one single command.
#
# Every time you add new payments in Stripe just run:
#     python3 run_pipeline.py
#
# It will:
# 1. Fetch latest payments from Stripe
# 2. Fetch today's FX rates
# 3. Fetch today's financial news
# 4. Load everything into DuckDB
# 5. Run SQL queries and show results
# 6. Rebuild the dashboard with fresh data
# ─────────────────────────────────────────────────────────────

import subprocess
import sys
from datetime import datetime

# Color codes for pretty terminal output
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
BLUE   = "\033[94m"
RESET  = "\033[0m"
BOLD   = "\033[1m"

def run_step(step_number, title, script):
    """
    Run a single pipeline step.
    Prints success or failure clearly.
    Stops the whole pipeline if any step fails.
    """
    print(f"\n{BLUE}{BOLD}[Step {step_number}/6]{RESET} {title}...")

    result = subprocess.run(
        [sys.executable, script],
        capture_output=False,   # show output live in terminal
    )

    if result.returncode == 0:
        print(f"{GREEN}✓ {title} completed{RESET}")
        return True
    else:
        print(f"{RED}✗ {title} FAILED — stopping pipeline{RESET}")
        print(f"{RED}  Fix the error above and run again{RESET}")
        return False

if __name__ == "__main__":
    start_time = datetime.now()

    print(f"\n{BOLD}{'═' * 50}{RESET}")
    print(f"{BOLD}  PayFlow Pipeline — {start_time.strftime('%Y-%m-%d %H:%M')}{RESET}")
    print(f"{BOLD}{'═' * 50}{RESET}")
    print("  Fetching fresh data from 3 APIs and")
    print("  rebuilding your database and dashboard.")

    # Define all steps in order
    steps = [
        (1, "Fetching Stripe payments",     "scripts/ingest_stripe.py"),
        (2, "Fetching live FX rates",       "scripts/ingest_fx_rates.py"),
        (3, "Fetching financial news",      "scripts/ingest_news.py"),
        (4, "Loading data into DuckDB",     "scripts/load_to_duckdb.py"),
        (5, "Running SQL analysis",         "scripts/query.py"),
        (6, "Building visual dashboard",    "scripts/dashboard.py"),
        (7, "Building visual dashboard",    "scripts/dashboard.py"),
    ]

    # Run each step — stop if any fails
    for step_num, title, script in steps:
        success = run_step(step_num, title, script)
        if not success:
            sys.exit(1)   # exit with error code

    # All done
    end_time  = datetime.now()
    duration  = (end_time - start_time).seconds

    print(f"\n{BOLD}{'═' * 50}{RESET}")
    print(f"{GREEN}{BOLD}  Pipeline complete in {duration}s{RESET}")
    print(f"  Dashboard saved to data/dashboard.png")
    print(f"  Database updated at payflow.duckdb")
    print(f"{BOLD}{'═' * 50}{RESET}\n")