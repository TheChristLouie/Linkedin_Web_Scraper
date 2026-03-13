"""
Job listing scraper: by-industry search, extract company + tech stack.
Outputs spreadsheet-ready data; supports gateway/expansion/anchor categorization.
"""
import re
import time
import csv
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import List, Optional

from config import (
    OUTPUT_DIR,
    INDUSTRIES,
    DELAY_BETWEEN_REQUESTS,
    DELAY_BETWEEN_INDUSTRIES,
    GATEWAY_KEYWORDS,
    EXPANSION_KEYWORDS,
    ANCHOR_KEYWORDS,
    LINKEDIN_EMAIL,
    LINKEDIN_PASSWORD,
    BROWSER_USER_DATA_DIR,
)


@dataclass
class JobListing:
    """Single job listing with company and tech stack."""
    title: str
    company: str
    company_url: str
    job_url: str
    industry: str
    location: str
    tech_stack: str  # comma-separated
    requirements: str
    tool_category: str  # gateway | expansion | anchor | uncategorized


# Common tech/tool patterns in job descriptions
TECH_PATTERNS = re.compile(
    r"\b("
    r"python|java|javascript|typescript|react|vue|angular|node\.?js|"
    r"sql|postgres|mysql|mongodb|redis|elasticsearch|"
    r"aws|azure|gcp|kubernetes|docker|terraform|"
    r"salesforce|hubspot|workday|sap|oracle|"
    r"tableau|power.?bi|looker|segment|amplitude|"
    r"slack|jira|confluence|github|gitlab|"
    r"excel|google.?sheets|airtable|notion"
    r")\b",
    re.I,
)


def extract_tech_stack(text: str) -> str:
    """Extract tech/tool mentions from job description."""
    if not text:
        return ""
    found = set(TECH_PATTERNS.findall(text.lower()))
    return ", ".join(sorted(found)) if found else ""


def categorize_tools(tech_stack: str) -> str:
    """
    Map tech stack string to gateway / expansion / anchor.
    Vision: gateway = entry, expansion = growth, anchor = core infra.
    """
    if not tech_stack:
        return "uncategorized"
    lower = tech_stack.lower()
    has_gateway = any(k in lower for k in GATEWAY_KEYWORDS)
    has_expansion = any(k in lower for k in EXPANSION_KEYWORDS)
    has_anchor = any(k in lower for k in ANCHOR_KEYWORDS)
    if has_anchor and not (has_gateway or has_expansion):
        return "anchor"
    if has_expansion and not has_gateway:
        return "expansion"
    if has_gateway:
        return "gateway"
    if has_anchor:
        return "anchor"
    if has_expansion:
        return "expansion"
    return "uncategorized"


# Realistic browser fingerprint to reduce detection
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
VIEWPORT = {"width": 1920, "height": 1080}


def _linkedin_login(page, timeout: int = 20000) -> bool:
    """Attempt LinkedIn login if credentials are set. Returns True if login likely succeeded."""
    if not (LINKEDIN_EMAIL and LINKEDIN_PASSWORD):
        return False
    try:
        page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded", timeout=timeout)
        time.sleep(2)
        # LinkedIn login form selectors (updated for current markup)
        email_sel = "input#username"
        pass_sel = "input#password"
        submit_sel = "button[type=submit]"
        page.fill(email_sel, LINKEDIN_EMAIL, timeout=5000)
        time.sleep(0.5)
        page.fill(pass_sel, LINKEDIN_PASSWORD, timeout=5000)
        time.sleep(0.5)
        page.click(submit_sel, timeout=5000)
        time.sleep(5)  # allow redirect and possible 2FA / checkpoint
        url = page.url
        if "checkpoint" in url or "challenge" in url.lower():
            # 2FA or security check – leave browser visible so user can complete
            return False
        if "feed" in url or "mynetwork" in url or "login" not in url:
            return True
        return False
    except Exception:
        return False


def _dismiss_signin_popup(page, timeout_ms: int = 3000) -> bool:
    """Click the X to close the sign-in popup if it's visible. Call after load and after opening a job."""
    close_selectors = [
        'button[aria-label="Dismiss"]',
        'button[aria-label="Close"]',
        'button[aria-label="dismiss"]',
        'button[aria-label="close"]',
        '[data-test-modal-close-btn]',
        '.modal__dismiss',
        "button.artdeco-modal__dismiss",
        ".msg-overlay-bubble-header__control button",
        "[class*='modal'] button[aria-label]",
    ]
    for _ in range(max(1, timeout_ms // 300)):
        for sel in close_selectors:
            try:
                btn = page.query_selector(sel)
                if btn and btn.is_visible():
                    btn.click(timeout=500)
                    time.sleep(0.5)
                    return True
            except Exception:
                continue
        time.sleep(0.3)
    return False


def _ensure_logged_in(page, search_url: str) -> bool:
    """Go to job search; if we see sign-in, try login. Returns True if we can scrape."""
    page.goto(search_url, wait_until="domcontentloaded", timeout=20000)
    time.sleep(DELAY_BETWEEN_REQUESTS)
    _dismiss_signin_popup(page)
    # Check if we're on a login/sign-in page
    if "authwall" in page.url or page.query_selector('form[action*="login"]'):
        if LINKEDIN_EMAIL and LINKEDIN_PASSWORD:
            return _linkedin_login(page)
        return False
    return True


def _job_cards_selectors():
    """Current and fallback selectors for LinkedIn job list items and fields."""
    return [
        ".jobs-search-results__list-item",
        "li.job-search-card",
        ".job-card-container",
        "[data-job-id]",
        "div.job-search-card",
    ], {
        "title": [".job-search-card__title", ".job-card-container__link", "a.job-card-list__title"],
        "company": [".job-search-card__subtitle", ".job-card-container__company-name", ".artdeco-entity-lockup__title"],
        "link": ["a.job-search-card__link", "a.job-card-list__title", "a[href*='/jobs/view/']", "a[href*='/jobs/']"],
        "company_link": ["a.job-search-card__subtitle-link", "a[href*='/company/']", ".job-card-container__company-name a"],
        "location": [".job-search-card__location", ".job-card-container__metadata-item"],
    }


# Selectors for the job description BODY (the big text block) – try these first
JOB_DESCRIPTION_BODY_SELECTORS = [
    ".jobs-description__content",
    ".jobs-box__html-content",
    ".jobs-description-content__content",
    ".jobs-description-content__text--stretch",
    "[class*='jobs-description__content']",
    "[class*='job-details__content']",
    ".jobs-box .jobs-description-content__content",
    "#job-details",
    "section.jobs-description",
]

# Fallback: whole right rail if body selectors miss
DETAIL_DESCRIPTION_SELECTORS = [
    ".jobs-search__right-rail",
    ".jobs-search__job-details",
    ".jobs-search__job-details .jobs-box__html-content",
    ".jobs-search__right-rail .jobs-box__html-content",
]

# Wait up to this long for detail panel to load after clicking a job
DETAIL_PANEL_WAIT_TIMEOUT_MS = 12000
DETAIL_PANEL_POLL_MS = 400

# "Show more" / "See more" in job description to expand full text
SHOW_MORE_SELECTORS = [
    "button.jobs-description__footer-button",
    ".jobs-box__html-content button[aria-expanded]",
    "button.jobs-description-content__footer-button",
    "button[aria-label*='more']",
    "button.inline-show-more-text__see-more-less-toggle",
    ".jobs-description .see-more-less-html__button",
    ".jobs-box button",
    "[class*='show-more']",
    "[class*='see-more']",
]


def _expand_show_more_in_job_detail(page) -> None:
    """Click 'Show more' / 'See more' in the job detail panel to load full description."""
    time.sleep(0.5)
    # Try Playwright role-based click (matches "Show more" / "See more" text)
    for label in ("Show more", "See more", "see more"):
        try:
            page.get_by_role("button", name=label).first.scroll_into_view_if_needed()
            page.get_by_role("button", name=label).first.click(timeout=2000)
            time.sleep(1.5)
            return
        except Exception:
            continue
    # Fallback: click any button in description area whose text looks like "show more"
    for sel in SHOW_MORE_SELECTORS:
        try:
            btns = page.query_selector_all(sel)
            for btn in btns:
                if not btn.is_visible():
                    continue
                text = (btn.inner_text() or "").strip().lower()
                if "show more" in text or "see more" in text:
                    btn.scroll_into_view_if_needed()
                    btn.click(timeout=2000)
                    time.sleep(1.5)
                    return
        except Exception:
            continue


def _scroll_right_panel(page, steps: int = 5, step_pause: float = 0.4) -> None:
    """
    Scroll the right-hand job detail panel so content (and 'Show more') loads and is visible.
    Prevents getting stuck when description is lazy-loaded or below the fold.
    """
    right_rail = page.query_selector(".jobs-search__right-rail") or page.query_selector(".jobs-search__job-details")
    if not right_rail:
        return
    try:
        for _ in range(steps):
            right_rail.evaluate("el => { el.scrollTop = el.scrollHeight; }")
            time.sleep(step_pause)
        time.sleep(0.3)
        # Scroll back up so we can read from top and "Show more" is in view
        right_rail.evaluate("el => { el.scrollTop = 0; }")
        time.sleep(0.3)
    except Exception:
        pass
    # Also try mouse wheel on the right half of the viewport (in case rail isn't the scroll container)
    try:
        box = right_rail.bounding_box()
        if box:
            x = box["x"] + box["width"] // 2
            y = box["y"] + box["height"] // 2
            for _ in range(steps):
                page.mouse.move(x, y)
                page.mouse.wheel(0, 300)
                time.sleep(step_pause)
            for _ in range(steps):
                page.mouse.wheel(0, -300)
                time.sleep(0.2)
    except Exception:
        pass


def _get_job_description_from_page(page) -> str:
    """
    Get the big job description body from the right panel. Tries description-specific
    containers first, then JS fallback to find the largest text block in the right rail.
    """
    # 1) Try description body selectors first (the actual paragraph content)
    for sel in JOB_DESCRIPTION_BODY_SELECTORS:
        try:
            el = page.query_selector(sel)
            if el:
                text = (el.inner_text() or "").strip()
                if len(text) >= 150:
                    return text
        except Exception:
            continue

    # 2) Try full right rail and take the longest substantial block
    for sel in DETAIL_DESCRIPTION_SELECTORS:
        try:
            el = page.query_selector(sel)
            if el:
                text = (el.inner_text() or "").strip()
                if len(text) >= 150:
                    return text
        except Exception:
            continue

    # 3) JS fallback: in the right rail, find the element with the most text (the description)
    try:
        js = """
        () => {
            const right = document.querySelector('.jobs-search__right-rail') || document.querySelector('.jobs-search__job-details');
            if (!right) return '';
            let best = '';
            const walk = (node) => {
                if (node.nodeType !== 1) return;
                const t = (node.innerText || '').trim();
                if (t.length > best.length && t.length > 200 && !node.querySelector('button')) best = t;
                for (const c of node.children) walk(c);
            };
            walk(right);
            return best;
        }
        """
        text = (page.evaluate(js) or "").strip()
        if len(text) >= 150:
            return text
    except Exception:
        pass

    return ""


def _click_job_and_get_detail(page, card, field_selectors) -> tuple:
    """
    Click the job card so the right-hand detail panel loads, wait for it, then return
    (requirements_text, company_url). Focuses on capturing the big description body.
    """
    job_link = None
    for link_sel in field_selectors["link"]:
        job_link = card.query_selector(link_sel)
        if job_link:
            break
    if not job_link:
        job_link = card.query_selector("a[href*='/jobs/']")
    if not job_link:
        return "", ""

    try:
        job_link.click()
        time.sleep(0.8)
        _dismiss_signin_popup(page)

        # Wait for URL to show this job is selected (panel has switched)
        try:
            page.wait_for_url(re.compile(r"currentJobId="), timeout=6000)
        except Exception:
            pass
        time.sleep(1)

        # Scroll the right panel so description and "Show more" load / become visible
        _scroll_right_panel(page, steps=6, step_pause=0.5)
        time.sleep(0.5)

        # Wait for description container to appear (up to 10s)
        deadline = time.time() + (DETAIL_PANEL_WAIT_TIMEOUT_MS / 1000.0)
        requirements = ""
        while time.time() < deadline:
            requirements = _get_job_description_from_page(page)
            if len(requirements) >= 200:
                break
            time.sleep(DETAIL_PANEL_POLL_MS / 1000.0)

        # Click "Show more" to expand the full description body
        _expand_show_more_in_job_detail(page)
        time.sleep(1)
        # Scroll right panel again so expanded content is in view
        _scroll_right_panel(page, steps=6, step_pause=0.5)
        time.sleep(1)
        # Re-read after expand – take longer result
        after = _get_job_description_from_page(page)
        if len(after) > len(requirements):
            requirements = after

        # Last resort: entire right rail text
        if not requirements or len(requirements) < 200:
            right_rail = page.query_selector(".jobs-search__right-rail") or page.query_selector(".jobs-search__job-details")
            if right_rail:
                requirements = (right_rail.inner_text() or "").strip()

        # Company URL from inside right panel only
        company_url = ""
        right_rail = page.query_selector(".jobs-search__right-rail") or page.query_selector(".jobs-search__job-details")
        if right_rail:
            for sel in [
                ".job-details-jobs-unified-top-card__company-name a",
                ".jobs-unified-top-card__company-name a",
                "a[href*='/company/']",
            ]:
                company_link = right_rail.query_selector(sel)
                if company_link:
                    company_url = (company_link.get_attribute("href") or "").split("?")[0]
                    if "/company/" in company_url:
                        break
        return requirements, company_url
    except Exception:
        return "", ""


def scrape_linkedin_jobs_for_industry(
    industry: str,
    headless: bool = True,
    max_listings: int = 50,
    context=None,
    page=None,
    use_persistent_profile: bool = True,
) -> List[JobListing]:
    """
    Scrape job search results for one industry.
    Uses Playwright; can reuse an existing context/page (e.g. after login).
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return _mock_results(industry, max_listings)

    results: List[JobListing] = []
    search_url = (
        "https://www.linkedin.com/jobs/search/"
        f"?keywords=jobs&f_TPR=r86400&f_I={_industry_to_linkedin_param(industry)}"
    )

    card_selectors, field_selectors = _job_cards_selectors()

    def scrape_with_page(pg):
        if not _ensure_logged_in(pg, search_url):
            return []
        cards = []
        for sel in card_selectors:
            cards = pg.query_selector_all(sel)
            if cards:
                break
        for card in cards[:max_listings]:
            try:
                title = company = job_url = location = company_url = ""
                for s in field_selectors["title"]:
                    el = card.query_selector(s)
                    if el:
                        title = el.inner_text().strip()
                        link_el = card.query_selector(field_selectors["link"][0]) or card.query_selector("a[href*='/jobs/']")
                        if link_el:
                            job_url = link_el.get_attribute("href") or ""
                        break
                for s in field_selectors["company"]:
                    el = card.query_selector(s)
                    if el:
                        company = el.inner_text().strip()
                        break
                for s in (field_selectors.get("company_link") or []):
                    el = card.query_selector(s)
                    if el and not company_url:
                        company_url = el.get_attribute("href") or ""
                        if "/company/" not in company_url:
                            company_url = ""
                        break
                for s in field_selectors["location"]:
                    el = card.query_selector(s)
                    if el:
                        location = el.inner_text().strip()
                        break
                if not job_url and card.query_selector("a"):
                    job_url = card.query_selector("a").get_attribute("href") or ""

                desc, detail_company_url = _click_job_and_get_detail(pg, card, field_selectors)
                if detail_company_url:
                    company_url = detail_company_url
                requirements = desc[:4000] if desc else ""
                tech_stack = extract_tech_stack(desc or title)
                tool_category = categorize_tools(tech_stack)
                results.append(
                    JobListing(
                        title=title,
                        company=company,
                        company_url=company_url,
                        job_url=job_url,
                        industry=industry,
                        location=location,
                        tech_stack=tech_stack,
                        requirements=requirements,
                        tool_category=tool_category,
                    )
                )
            except Exception:
                continue
            time.sleep(DELAY_BETWEEN_REQUESTS)
        return results

    if context is not None and page is not None:
        scrape_with_page(page)
        return results

    with sync_playwright() as p:
        launch_opts = {"headless": headless}
        if use_persistent_profile and BROWSER_USER_DATA_DIR:
            BROWSER_USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
            context = p.chromium.launch_persistent_context(
                str(BROWSER_USER_DATA_DIR),
                headless=headless,
                user_agent=USER_AGENT,
                viewport=VIEWPORT,
                ignore_https_errors=True,
            )
            page = context.pages[0] if context.pages else context.new_page()
        else:
            browser = p.chromium.launch(**launch_opts)
            context = browser.new_context(user_agent=USER_AGENT, viewport=VIEWPORT)
            page = context.new_page()
        try:
            if not page.url or "linkedin" not in page.url:
                page.goto("https://www.linkedin.com/", wait_until="domcontentloaded", timeout=15000)
                time.sleep(2)
            results = scrape_with_page(page)
        finally:
            context.close()

    return results


def _scroll_job_list(page, card_selectors: list, target_count: int, scroll_pause: float = 1.5, max_scrolls: int = 30) -> None:
    """Scroll the jobs list container to lazy-load more job cards until we have target_count or no new cards."""
    for _ in range(max_scrolls):
        cards = []
        for sel in card_selectors:
            cards = page.query_selector_all(sel)
            if cards:
                break
        if len(cards) >= target_count:
            return
        # Scroll the jobs list (left column) – try common class names
        list_el = page.query_selector(".jobs-search-results__list") or page.query_selector(".scaffold-layout__list") or page.query_selector("[class*='jobs-search-results']")
        if list_el:
            list_el.evaluate("el => el.scrollTop = el.scrollHeight")
        else:
            page.evaluate("window.scrollBy(0, 600)")
        time.sleep(scroll_pause)
        # Also try scrolling the main content
        page.mouse.wheel(0, 400)
        time.sleep(scroll_pause)


def _parse_title_company_from_job_url(job_url: str) -> tuple:
    """Extract title and company from LinkedIn job URL slug. e.g. .../view/clinical-trial-associate-at-cambrian-bio-4383834537 -> ('Clinical Trial Associate', 'Cambrian Bio')."""
    if not job_url or "/jobs/view/" not in job_url:
        return "", ""
    try:
        slug = job_url.split("/jobs/view/")[-1].split("?")[0].strip()
        # format: job-title-at-company-name-123456
        if "-at-" not in slug:
            return "", ""
        parts = slug.split("-at-", 1)
        title_slug = (parts[0] or "").strip()
        company_slug = (parts[1] or "").strip()
        # remove trailing -ID (digits)
        company_slug = re.sub(r"-\d+$", "", company_slug)
        title = " ".join(w.capitalize() for w in title_slug.split("-")) if title_slug else ""
        company = " ".join(w.capitalize() for w in company_slug.split("-")) if company_slug else ""
        return title, company
    except Exception:
        return "", ""


def _industry_to_linkedin_param(industry: str) -> str:
    """Map display industry name to LinkedIn f_I value if needed."""
    # LinkedIn uses numeric industry IDs; here we pass through (you can add a mapping)
    return industry.replace(" ", "%20")


def _mock_results(industry: str, n: int) -> List[JobListing]:
    """Return mock data when Playwright not used or for testing."""
    return [
        JobListing(
            title=f"Sample Role {i}",
            company=f"Sample Company {i}",
            company_url="",
            job_url="",
            industry=industry,
            location="Remote",
            tech_stack="python, sql, aws",
            requirements="",
            tool_category="anchor" if i % 3 == 0 else "expansion" if i % 3 == 1 else "gateway",
        )
        for i in range(min(n, 5))
    ]


def run_scraper(
    industries: Optional[List[str]] = None,
    max_per_industry: int = 50,
    headless: bool = True,
    use_persistent_profile: bool = True,
) -> Path:
    """
    Run full scrape by industry and write spreadsheet.
    Uses one browser session (persistent profile + optional login) to bypass barrier.
    Returns path to output file.
    """
    industries = industries or INDUSTRIES
    all_rows: List[JobListing] = []

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        for ind in industries:
            all_rows.extend(_mock_results(ind, max_per_industry))
        out_path = OUTPUT_DIR / "job_listings_company_techstack.csv"
        fieldnames = ["title", "company", "company_url", "job_url", "industry", "location", "tech_stack", "requirements", "tool_category"]
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            for row in all_rows:
                w.writerow(asdict(row))
        return out_path

    with sync_playwright() as p:
        if use_persistent_profile and BROWSER_USER_DATA_DIR:
            BROWSER_USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
            context = p.chromium.launch_persistent_context(
                str(BROWSER_USER_DATA_DIR),
                headless=headless,
                user_agent=USER_AGENT,
                viewport=VIEWPORT,
                ignore_https_errors=True,
            )
            page = context.pages[0] if context.pages else context.new_page()
        else:
            browser = p.chromium.launch(headless=headless)
            context = browser.new_context(user_agent=USER_AGENT, viewport=VIEWPORT)
            page = context.new_page()

        try:
            if not page.url or "linkedin" not in page.url:
                page.goto("https://www.linkedin.com/", wait_until="domcontentloaded", timeout=15000)
                time.sleep(2)
            for ind in industries:
                search_url = (
                    "https://www.linkedin.com/jobs/search/"
                    f"?keywords=jobs&f_TPR=r86400&f_I={_industry_to_linkedin_param(ind)}"
                )
                if not _ensure_logged_in(page, search_url):
                    pass  # still try to scrape in case selectors find something
                _dismiss_signin_popup(page)  # close sign-in popup so we can use the list
                card_selectors, field_selectors = _job_cards_selectors()
                # Scroll job list to load more cards (LinkedIn lazy-loads)
                _scroll_job_list(page, card_selectors, max_per_industry)
                n_to_scrape = max_per_industry
                for i in range(n_to_scrape):
                    try:
                        _dismiss_signin_popup(page)
                        # Re-query cards each time (we came back from job detail page)
                        cards = []
                        for sel in card_selectors:
                            cards = page.query_selector_all(sel)
                            if cards:
                                break
                        if i >= len(cards):
                            break
                        card = cards[i]
                        title = company = job_url = location = company_url = ""
                        for s in field_selectors["title"]:
                            el = card.query_selector(s)
                            if el:
                                title = el.inner_text().strip()
                                link_el = card.query_selector(field_selectors["link"][0]) if field_selectors["link"] else card.query_selector("a[href*='/jobs/']")
                                if link_el:
                                    job_url = link_el.get_attribute("href") or ""
                                break
                        for s in field_selectors["company"]:
                            el = card.query_selector(s)
                            if el:
                                company = el.inner_text().strip()
                                break
                        # Company URL only from detail panel (avoid same link for every row)
                        for s in field_selectors["location"]:
                            el = card.query_selector(s)
                            if el:
                                location = el.inner_text().strip()
                                break
                        if not job_url and card.query_selector("a"):
                            job_url = card.query_selector("a").get_attribute("href") or ""

                        # Click job → read detail → then we go back to search
                        desc, detail_company_url = _click_job_and_get_detail(page, card, field_selectors)
                        company_url = detail_company_url or ""
                        # Fallback: title/company from job URL slug when card selectors miss
                        if not title or not company:
                            parsed_title, parsed_company = _parse_title_company_from_job_url(job_url)
                            if not title:
                                title = parsed_title
                            if not company:
                                company = parsed_company
                        requirements = desc[:4000] if desc else ""
                        tech_stack = extract_tech_stack(desc or title)
                        tool_category = categorize_tools(tech_stack)
                        all_rows.append(
                            JobListing(
                                title=title,
                                company=company,
                                company_url=company_url,
                                job_url=job_url,
                                industry=ind,
                                location=location,
                                tech_stack=tech_stack,
                                requirements=requirements,
                                tool_category=tool_category,
                            )
                        )
                        # Go back to search page so next iteration can click the next job
                        page.go_back()
                        page.wait_for_load_state("domcontentloaded", timeout=10000)
                        time.sleep(1)
                    except Exception:
                        continue
                    time.sleep(DELAY_BETWEEN_REQUESTS)
                time.sleep(DELAY_BETWEEN_INDUSTRIES)
        finally:
            context.close()

    out_path = OUTPUT_DIR / "job_listings_company_techstack.csv"
    fieldnames = ["title", "company", "company_url", "job_url", "industry", "location", "tech_stack", "requirements", "tool_category"]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in all_rows:
            w.writerow(asdict(row))
    return out_path


if __name__ == "__main__":
    run_scraper(max_per_industry=10)
    print("Done. Check output/job_listings_company_techstack.csv")
