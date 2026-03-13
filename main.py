"""
Entry point: run by-industry job scrape and produce spreadsheet.
Deliverable: Company + tech stack requirements, with gateway/expansion/anchor categorization.
"""
import argparse
from pathlib import Path

from config import OUTPUT_DIR, INDUSTRIES
from scraper import run_scraper


def main():
    parser = argparse.ArgumentParser(
        description="Scrape job listings by industry → spreadsheet (company + tech stack)."
    )
    parser.add_argument(
        "--industries",
        nargs="*",
        default=INDUSTRIES,
        help="Industries to scrape (default: config.INDUSTRIES)",
    )
    parser.add_argument(
        "--max-per-industry",
        type=int,
        default=25,
        help="Max job listings per industry (default: 25)",
    )
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Show browser window",
    )
    parser.add_argument(
        "--excel",
        action="store_true",
        default=True,
        help="Export to .xlsx (default: True)",
    )
    parser.add_argument(
        "--no-excel",
        action="store_true",
        help="Skip Excel export, only write CSV",
    )
    parser.add_argument(
        "--no-persistent",
        action="store_true",
        help="Don't use persistent browser profile (use if browser won't start or profile is locked)",
    )
    args = parser.parse_args()
    do_excel = args.excel and not args.no_excel

    csv_path = run_scraper(
        industries=args.industries,
        max_per_industry=args.max_per_industry,
        headless=not args.no_headless,
        use_persistent_profile=not args.no_persistent,
    )
    print(f"CSV: {csv_path}")

    # Always write Excel unless --no-excel
    if do_excel:
        try:
            from export_excel import csv_to_excel
            xlsx = csv_to_excel(csv_path)
            print(f"Excel: {xlsx}")
        except Exception as e:
            print(f"Excel export failed: {e}")

    print("Done. Use data to categorize tools: gateway (entry), expansion (growth), anchor (core).")


if __name__ == "__main__":
    main()
