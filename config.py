"""
Configuration for industry-based job search and tool categorization.
"""
import os
from pathlib import Path

# Load .env so LINKEDIN_EMAIL / LINKEDIN_PASSWORD are available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Output
OUTPUT_DIR = Path(__file__).parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

# Persistent browser profile (reuse cookies/session to bypass login)
BROWSER_USER_DATA_DIR = Path(__file__).parent / "browser_data"

# Industries to scrape (customize for Job Board Search & PLS Interview focus)
INDUSTRIES = [
    "Technology",
    "Financial Services",
    "Healthcare",
    "Retail",
    "Manufacturing",
    "Consulting",
    "Education",
    "Media",
    "Real Estate",
    "Energy",
]

# Tool categorization buckets (for your gateway / expansion / anchor vision)
# Gateway = entry-point tools (e.g. CRM, ATS)
# Expansion = growth/scale tools (e.g. marketing automation, analytics)
# Anchor = core infra (e.g. ERP, cloud, security)
TOOL_CATEGORIES = {
    "gateway": [],
    "expansion": [],
    "anchor": [],
}

# Keywords that suggest each category (extend based on your taxonomy)
GATEWAY_KEYWORDS = ["crm", "ats", "hrms", "recruiting", "applicant", "hiring"]
EXPANSION_KEYWORDS = ["marketing", "analytics", "automation", "growth", "bi", "reporting"]
ANCHOR_KEYWORDS = ["erp", "sap", "oracle", "aws", "azure", "gcp", "security", "infrastructure"]

# Optional: LinkedIn credentials (use .env; scraping may require login)
LINKEDIN_EMAIL = os.getenv("LINKEDIN_EMAIL", "")
LINKEDIN_PASSWORD = os.getenv("LINKEDIN_PASSWORD", "")

# Rate limiting (seconds between requests)
DELAY_BETWEEN_REQUESTS = 2
DELAY_BETWEEN_INDUSTRIES = 5
