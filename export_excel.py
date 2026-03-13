"""
Export scraped job data to Excel (.xlsx) for the deliverable spreadsheet.
"""
from pathlib import Path
import pandas as pd

from config import OUTPUT_DIR


def csv_to_excel(csv_path: Path = None, excel_path: Path = None) -> Path:
    """Convert CSV output to Excel spreadsheet."""
    csv_path = csv_path or OUTPUT_DIR / "job_listings_company_techstack.csv"
    excel_path = excel_path or OUTPUT_DIR / "job_listings_company_techstack.xlsx"

    if not csv_path.exists():
        raise FileNotFoundError(f"Run the scraper first to generate {csv_path}")

    df = pd.read_csv(csv_path)
    # Column order: company and tech stack prominent for your deliverable
    cols = [
        "company",
        "industry",
        "tech_stack",
        "tool_category",
        "title",
        "location",
        "job_url",
        "company_url",
        "requirements",
    ]
    df = df[[c for c in cols if c in df.columns]]
    df.to_excel(excel_path, index=False, sheet_name="Jobs")
    return excel_path


if __name__ == "__main__":
    p = csv_to_excel()
    print(f"Spreadsheet saved: {p}")
