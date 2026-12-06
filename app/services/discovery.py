"""Opportunity discovery across public job APIs, URL scraping, and search query builders."""

from __future__ import annotations

import csv
import io
import re
from urllib.parse import quote_plus, urlparse

import httpx
from bs4 import BeautifulSoup


USER_AGENT = "ColdEmailAI/1.0 (+https://github.com/open-source/ceai)"


def _is_internship_text(text: str) -> bool:
    lowered = text.lower()
    return any(tok in lowered for tok in ("intern", "internship", "co-op", "coop", "trainee", "apprentice", "student"))


def _clean_html(raw: str, max_len: int = 2000) -> str:
    if not raw:
        return ""
    soup = BeautifulSoup(raw, "html.parser")
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    return text[:max_len]


def build_search_links(query: str, internship_only: bool = True) -> list[dict[str, str]]:
    """Build direct search URLs for LinkedIn, Greenhouse, Lever, Ashby, and Wellfound."""
    effective_query = query.strip() or "software engineer"
    if internship_only and "intern" not in effective_query.lower():
        effective_query = f"{effective_query} intern"

    q_encoded = quote_plus(effective_query)
    return [
        {
            "platform": "LinkedIn Jobs",
            "url": f"https://www.linkedin.com/jobs/search/?keywords={q_encoded}&f_E=1",
            "hint": "Entry-level & Internship filter on LinkedIn",
        },
        {
            "platform": "Greenhouse Boards",
            "url": f"https://www.google.com/search?q={quote_plus('site:boards.greenhouse.io ' + effective_query)}",
            "hint": "Direct ATS internship postings on Greenhouse",
        },
        {
            "platform": "Lever Boards",
            "url": f"https://www.google.com/search?q={quote_plus('site:jobs.lever.co ' + effective_query)}",
            "hint": "Direct ATS internship postings on Lever",
        },
        {
            "platform": "Ashby Boards",
            "url": f"https://www.google.com/search?q={quote_plus('site:jobs.ashbyhq.com ' + effective_query)}",
            "hint": "Startup internship postings on Ashby",
        },
        {
            "platform": "Y Combinator / Work at a Startup",
            "url": f"https://www.workatastartup.com/jobs?query={q_encoded}",
            "hint": "YC startups hiring interns & engineers",
        },
    ]


async def search_remotive(query: str, internship_only: bool, limit: int = 10) -> list[dict]:
    """Fetch remote opportunities from Remotive's public API."""
    url = f"https://remotive.com/api/remote-jobs?search={quote_plus(query)}&limit={min(limit * 2, 40)}"
    results: list[dict] = []
    async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        jobs = resp.json().get("jobs", [])
        for job in jobs:
            title = job.get("title", "")
            desc = _clean_html(job.get("description", ""))
            is_intern = _is_internship_text(f"{title} {job.get('job_type', '')}")
            if internship_only and not is_intern:
                continue
            results.append(
                {
                    "company_name": job.get("company_name", "Unknown Company"),
                    "title": title,
                    "source": "remotive",
                    "url": job.get("url", ""),
                    "location": job.get("candidate_required_location", "Remote") or "Remote",
                    "is_internship": is_intern,
                    "is_proactive": False,
                    "description": desc,
                    "contact_email": "",
                }
            )
            if len(results) >= limit:
                break
    return results


async def search_arbeitnow(query: str, internship_only: bool, limit: int = 10) -> list[dict]:
    """Fetch jobs/internships from Arbeitnow's public API."""
    url = "https://www.arbeitnow.com/api/job-board-api"
    q_words = [w for w in query.lower().split() if len(w) > 2]
    results: list[dict] = []
    async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        jobs = resp.json().get("data", [])
        for job in jobs:
            title = job.get("title", "")
            desc = _clean_html(job.get("description", ""))
            haystack = f"{title} {desc} {' '.join(job.get('tags', []))}".lower()
            is_intern = _is_internship_text(haystack)
            if internship_only and not is_intern:
                continue
            if q_words and not any(w in haystack for w in q_words):
                continue
            results.append(
                {
                    "company_name": job.get("company_name", "Unknown Company"),
                    "title": title,
                    "source": "arbeitnow",
                    "url": job.get("url", ""),
                    "location": job.get("location", "Remote") or "Remote",
                    "is_internship": is_intern,
                    "is_proactive": False,
                    "description": desc,
                    "contact_email": "",
                }
            )
            if len(results) >= limit:
                break
    return results


async def search_themuse(query: str, internship_only: bool, limit: int = 10) -> list[dict]:
    """Fetch internships & entry-level roles from The Muse public API."""
    level = "Internship" if internship_only else "Entry Level"
    url = f"https://www.themuse.com/api/public/jobs?level={quote_plus(level)}&page=1"
    q_words = [w for w in query.lower().split() if len(w) > 2 and w not in {"intern", "internship"}]
    results: list[dict] = []
    async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        jobs = resp.json().get("results", [])
        for job in jobs:
            title = job.get("name", "")
            desc = _clean_html(job.get("contents", ""))
            haystack = f"{title} {desc}".lower()
            if q_words and not any(w in haystack for w in q_words):
                continue
            company = (job.get("company") or {}).get("name", "Unknown Company")
            locs = [loc.get("name", "") for loc in job.get("locations", []) if loc.get("name")]
            results.append(
                {
                    "company_name": company,
                    "title": title,
                    "source": "themuse",
                    "url": (job.get("refs") or {}).get("landing_page", ""),
                    "location": ", ".join(locs[:2]) or "Remote / Various",
                    "is_internship": internship_only or _is_internship_text(title),
                    "is_proactive": False,
                    "description": desc,
                    "contact_email": "",
                }
            )
            if len(results) >= limit:
                break
    return results


async def discover_opportunities(
    query: str,
    internship_only: bool = True,
    sources: list[str] | None = None,
    limit: int = 15,
) -> dict:
    """Run selected discovery connectors and return results + errors + external search links."""
    selected = sources or ["remotive", "arbeitnow", "themuse"]
    per_source = max(5, limit // max(1, len(selected)))
    items: list[dict] = []
    errors: list[str] = []

    source_map = {
        "remotive": search_remotive,
        "arbeitnow": search_arbeitnow,
        "themuse": search_themuse,
    }

    for src in selected:
        fn = source_map.get(src)
        if not fn:
            continue
        try:
            items.extend(await fn(query, internship_only, per_source))
        except Exception as exc:
            errors.append(f"{src}: {exc}")

    return {
        "items": items[:limit],
        "errors": errors,
        "search_links": build_search_links(query, internship_only),
    }


async def scrape_job_url(url: str) -> dict:
    """Fetch any job posting or company careers URL and extract title, company, text, and email."""
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        html = resp.text

    soup = BeautifulSoup(html, "html.parser")
    page_title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    h1 = soup.find("h1")
    h1_text = h1.get_text(" ", strip=True) if h1 else ""
    title = h1_text or page_title or "Imported Opportunity"

    parsed = urlparse(url)
    host = parsed.netloc.replace("www.", "")
    company_guess = host.split(".")[0].capitalize() if host else "Company"

    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))[:2500]

    emails = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", html)
    filtered_emails = [
        e for e in emails
        if not any(bad in e.lower() for bad in ("noreply", "no-reply", "sentry", "example.com", "wixpress"))
    ]

    return {
        "company_name": company_guess,
        "title": title[:240],
        "source": "url_import",
        "url": url,
        "location": "Remote / See listing",
        "is_internship": _is_internship_text(f"{title} {text[:400]}"),
        "is_proactive": False,
        "description": text,
        "contact_email": filtered_emails[0] if filtered_emails else "",
    }


def parse_companies_csv(csv_text: str) -> list[dict]:
    """Parse a CSV of target companies for proactive internship outreach."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    companies: list[dict] = []
    for row in reader:
        norm = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
        name = norm.get("name") or norm.get("company") or norm.get("company_name")
        if not name:
            continue
        accepts_raw = norm.get("accepts_internships", "true").lower()
        open_raw = norm.get("has_open_roles", "false").lower()
        companies.append(
            {
                "name": name,
                "domain": norm.get("domain", ""),
                "industry": norm.get("industry", "Technology") or "Technology",
                "careers_url": norm.get("careers_url", norm.get("url", "")),
                "accepts_internships": accepts_raw in {"true", "1", "yes", "y"},
                "has_open_roles": open_raw in {"true", "1", "yes", "y"},
                "contact_name": norm.get("contact_name", ""),
                "contact_role": norm.get("contact_role", "Recruiting / Engineering"),
                "contact_email": norm.get("contact_email", norm.get("email", "")),
                "notes": norm.get("notes", ""),
            }
        )
    return companies
