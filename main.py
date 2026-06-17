import argparse
import subprocess
import os
import sys
from datetime import datetime

# Configuration
CRON_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.join(CRON_DIR, "scripts")
LOGS_DIR = os.path.join(CRON_DIR, "logs")

# Ensure logs directory exists
os.makedirs(LOGS_DIR, exist_ok=True)

def run_script(script_name, description):
    """Utility to run a python script and log output."""
    script_path = os.path.join(SCRIPTS_DIR, script_name)
    if not os.path.exists(script_path):
        print(f"Error: Script not found at {script_path}")
        return False

    print(f"\n>>> Running {description} ({script_name})...")
    
    # We run using the current python executable
    try:
        # Use subprocess.run for synchronous execution
        result = subprocess.run([sys.executable, script_path], check=True)
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error executing {script_name}: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(description="DawaFinder Medicine Update Orchestrator")
    
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--full", action="store_true", help="Full Update: Scrape HealthWire -> Sync DB -> Clean Duplicates")
    group.add_argument("--scrape", action="store_true", help="Run HealthWire Scraper only")
    group.add_argument("--sync", action="store_true", help="Run Database Sync only (from latest CSV)")
    group.add_argument("--prices", action="store_true", help="Run Sehat/MedicalStore Price Extractor")
    group.add_argument("--clean", action="store_true", help="Run Duplicate Removal only")

    args = parser.parse_args()

    # Default to showing help if no arguments
    if not any(vars(args).values()):
        parser.print_help()
        return

    start_time = datetime.now()
    print(f"========================================")
    print(f"DawaFinder Orchestrator Started: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"========================================")

    success = True

    if args.full:
        print("Executing Full Update Workflow...")
        if run_script("scraper.py", "HealthWire Scraper"):
            if run_script("db_sync.py", "Database Sync"):
                run_script("remove_duplicates.py", "Duplicate Removal")
            else:
                success = False
        else:
            success = False

    elif args.scrape:
        success = run_script("scraper.py", "HealthWire Scraper")

    elif args.sync:
        success = run_script("db_sync.py", "Database Sync")

    elif args.prices:
        success = run_script("price_extractor.py", "Price Extractor")

    elif args.clean:
        success = run_script("remove_duplicates.py", "Duplicate Removal")

    end_time = datetime.now()
    duration = end_time - start_time
    
    print(f"\n========================================")
    status = "SUCCESS" if success else "FAILED (Check logs/output for details)"
    print(f"Status: {status}")
    print(f"Finished at: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Total Duration: {duration}")
    print(f"========================================")

if __name__ == "__main__":
    main()
