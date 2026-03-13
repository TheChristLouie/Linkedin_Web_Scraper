# LinkedIn Job Scraper (by industry)

**Deliverable:** Spreadsheet with **company** and **tech stack requirements**, with tools categorized as **gateway**, **expansion**, or **anchor** for your analysis.

## What it does

- Scrapes job listings **by industry** (Job Board Search style; adaptable for PLS Interview–type views).
- Extracts **company** and **tech stack** from listings.
- Outputs **CSV** (and optional **Excel**) with columns: company, industry, tech_stack, tool_category, title, location, job_url, etc.
- **Tool categorization** (vision):
  - **Gateway** – entry-point tools (e.g. CRM, ATS, recruiting).
  - **Expansion** – growth/scale tools (e.g. marketing, analytics, BI).
  - **Anchor** – core infra (e.g. ERP, cloud, security).

You use the spreadsheet to map tools into these three buckets.

## Important: LinkedIn and scraping

LinkedIn's **Terms of Service prohibit scraping** and they use strong anti-bot measures (login walls, rate limits, CAPTCHAs). This project is a **structure and template** that:

1. Uses **Playwright** for browser automation (for when you use it against other job boards or with explicit permission).
2. Can be switched to **LinkedIn's official APIs** or **approved data providers** (e.g. LinkedIn Job Wrapping API, partners like RapidAPI/Proxycurl) for production.
3. Falls back to **mock data** if Playwright isn't installed or you only want to test the pipeline.

For any real LinkedIn data, prefer **official APIs or licensed data** to stay compliant.

## Setup

```bash
cd linkedin-job-scraper
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
# source venv/bin/activate

pip install -r requirements.txt
playwright install chromium
```

Optional: copy `.env.example` to `.env` and set `LINKEDIN_EMAIL` / `LINKEDIN_PASSWORD` if you add login flow later.

## Run

```bash
# Default: all industries in config, 25 listings per industry, CSV only
python main.py

# Limit industries and get Excel too
python main.py --industries Technology "Financial Services" --max-per-industry 50 --excel

# Show browser (useful for debugging)
python main.py --no-headless
```

Output:

- `output/job_listings_company_techstack.csv`
- `output/job_listings_company_techstack.xlsx` (if `--excel`)

## Config

- **Industries:** `config.py` → `INDUSTRIES`
- **Tool categories / keywords:** `config.py` → `GATEWAY_KEYWORDS`, `EXPANSION_KEYWORDS`, `ANCHOR_KEYWORDS`
- **Rate limits:** `DELAY_BETWEEN_REQUESTS`, `DELAY_BETWEEN_INDUSTRIES`

## Project layout

```
linkedin-job-scraper/
├── config.py          # Industries, tool keywords, paths
├── scraper.py         # By-industry scrape, tech extraction, categorization
├── export_excel.py    # CSV → Excel
├── main.py            # CLI entry point
├── requirements.txt
├── .env.example
└── output/            # CSV and Excel output
```

## Using the data

1. Open the CSV or Excel file.
2. Use **company** and **tech_stack** (and **requirements**) to identify which tools appear most.
3. Use **tool_category** (gateway / expansion / anchor) as a first pass; refine keywords in `config.py` and re-run or re-categorize in the sheet.

This gives you a single spreadsheet deliverable: company + tech stack requirements, ready to categorize tools into gateway, expansion, and anchor.
