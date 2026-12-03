"""
Job Search Agent for Freshers (Data Science / ML / Tech)
--------------------------------------------------
Fetches job postings from free job-board APIs, then hard-filters to:
  - Entry-level / fresher roles only (0-2 years experience, no senior/lead/manager roles)
  - Jobs located in your preferred cities (Mumbai, Pune, Bangalore, Hyderabad, Chennai),
    or explicitly remote roles
and emails you a digest of new matching postings.

Data sources used (both legitimate, no scraping/ToS issues):
  1. Adzuna API   -> https://developer.adzuna.com/  (free tier, India feed available)
  2. Arbeitnow API -> https://www.arbeitnow.com/api  (free, no key required, mostly remote/EU jobs)

Setup:
  1. pip install requests
  2. Get a free Adzuna app_id + app_key: https://developer.adzuna.com/ (instant signup)
  3. Get a Gmail "App Password" (NOT your normal password):
     https://myaccount.google.com/apppasswords
  4. Fill in the CONFIG section below (or use environment variables, see bottom of file)
  5. Run: python job_agent.py
  6. To automate daily, see the "Scheduling" note at the bottom of this file.
"""

import os
import re
import json
import smtplib
import requests
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# ============== CONFIG ==============
# Fill these in, or set them as environment variables of the same name.

ADZUNA_APP_ID = os.environ.get("ADZUNA_APP_ID", "Enter APP Id")
ADZUNA_APP_KEY = os.environ.get("ADZUNA_APP_KEY", "Enter APP Key")
ADZUNA_COUNTRY = "in"  # India. Use "gb", "us", etc. for other countries.

GMAIL_SENDER = os.environ.get("GMAIL_SENDER", "Enter Sender Email Id")
GMAIL_APP_PASSWORD = os.environ.get("GMAIL_APP_PASSWORD", "Gmail App password ")
RECIPIENT_EMAIL = os.environ.get("RECIPIENT_EMAIL", "Enter Receivers email Id ")

# Your skill profile - used to score/filter postings
SKILLS = [
    "data science", "machine learning", "python", "sql",
    "web development", "artificial intelligence", "deep learning",
    "pandas", "numpy", "scikit-learn", "data analyst", "web developer",
    "html", "css", "javascript", "react", "software engineer", "software developer"
]

# Cities you're open to working in. A job must mention one of these,
# OR be explicitly remote, to be included. Matching is case-insensitive
# and substring-based (e.g. "Bengaluru" also matches "bangalore" via alias below).
PREFERRED_LOCATIONS = [
    "mumbai", "pune", "bangalore", "bengaluru", "hyderabad", "chennai"
]
ALSO_ACCEPT_REMOTE = True  # set False if you only want on-site roles in the cities above

# Broad search queries covering DS/ML/analytics plus general entry-level tech roles
SEARCH_QUERIES = [
    "data scientist fresher", "machine learning engineer fresher",
    "data analyst fresher", "python developer fresher",
    "software engineer fresher", "web developer fresher",
    "SQL developer fresher", "junior data scientist", "graduate trainee IT"
]

# Keywords that indicate a role is fresher/entry-level friendly
FRESHER_KEYWORDS = [
    "fresher", "entry level", "entry-level", "junior", "trainee",
    "graduate", "intern", "internship", "associate", "campus hire"
]

# Keywords that usually signal a role is NOT for freshers - hard filtered out.
# Kept as a backstop alongside the numeric year-range check below.
SENIOR_KEYWORDS = [
    "senior", "sr.", "sr ", "lead ", "principal", "staff engineer",
    "manager", "director", "head of", "architect", "expert level"
]

# Matches patterns like "3+ years", "5-7 years", "minimum 4 years"
EXPERIENCE_PATTERN = re.compile(
    r"(\d+)\s*\+?\s*(?:-|to)?\s*(\d+)?\s*year", re.IGNORECASE
)

STATE_FILE = os.path.join(os.path.dirname(__file__), "seen_jobs.json")
# =====================================


def location_matches(location_text):
    """True if job location is one of the preferred cities, or remote (if allowed)."""
    loc = (location_text or "").lower()
    if ALSO_ACCEPT_REMOTE and "remote" in loc:
        return True
    return any(city in loc for city in PREFERRED_LOCATIONS)


def experience_is_fresher_friendly(text):
    """
    Inspect text for explicit year-experience mentions like '3+ years' or '0-2 years'.
    Returns False only if a clearly senior requirement (min years >= 3) is found.
    Returns True if no explicit range is found, or the range fits a fresher (<=2 years).
    """
    for match in EXPERIENCE_PATTERN.finditer(text):
        low = int(match.group(1))
        if low >= 3:
            return False
    return True


def load_seen_jobs():
    """Load previously emailed job IDs so we don't send duplicates."""
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return set(json.load(f))
    return set()


def save_seen_jobs(seen_ids):
    with open(STATE_FILE, "w") as f:
        json.dump(list(seen_ids), f)


def fetch_adzuna_jobs(query):
    """Fetch jobs from Adzuna API for a given search query."""
    url = f"https://api.adzuna.com/v1/api/jobs/{ADZUNA_COUNTRY}/search/1"
    params = {
        "app_id": ADZUNA_APP_ID,
        "app_key": ADZUNA_APP_KEY,
        "what": query,
        "results_per_page": 50,  # cast a wider net since we filter hard by city + experience after
        "sort_by": "date",
    }
    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        jobs = []
        for item in data.get("results", []):
            jobs.append({
                "id": f"adzuna_{item.get('id')}",
                "title": item.get("title", ""),
                "company": item.get("company", {}).get("display_name", "Unknown"),
                "location": item.get("location", {}).get("display_name", ""),
                "description": item.get("description", ""),
                "url": item.get("redirect_url", ""),
                "source": "Adzuna",
            })
        return jobs
    except requests.RequestException as e:
        print(f"[Adzuna] Error fetching '{query}': {e}")
        return []


def fetch_arbeitnow_jobs(query):
    """Fetch jobs from Arbeitnow API (no key needed). Filters client-side by query."""
    url = "https://www.arbeitnow.com/api/job-board-api"
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        jobs = []
        q_lower = query.lower()
        for item in data.get("data", []):
            title = item.get("title", "")
            desc = item.get("description", "")
            if q_lower not in title.lower() and q_lower not in desc.lower():
                continue
            jobs.append({
                "id": f"arbeitnow_{item.get('slug')}",
                "title": title,
                "company": item.get("company_name", "Unknown"),
                "location": item.get("location", "") or ("Remote" if item.get("remote") else ""),
                "description": desc,
                "url": item.get("url", ""),
                "source": "Arbeitnow",
            })
        return jobs
    except requests.RequestException as e:
        print(f"[Arbeitnow] Error fetching '{query}': {e}")
        return []


def score_job(job):
    """
    Return a relevance score; higher = better match for a fresher tech candidate.
    Returns -1 (hard filtered out) for senior roles or roles outside preferred cities.
    """
    text = (job["title"] + " " + job["description"]).lower()

    # Hard filters first - these fully exclude the job regardless of skill match
    if not location_matches(job["location"]):
        return -1
    if any(kw in text for kw in SENIOR_KEYWORDS):
        return -1
    if not experience_is_fresher_friendly(text):
        return -1

    score = 0
    for skill in SKILLS:
        if skill in text:
            score += 2
    for kw in FRESHER_KEYWORDS:
        if kw in text:
            score += 3  # fresher-friendly signals weighted higher
    return score


def build_email_body(jobs):
    lines = [f"Found {len(jobs)} new fresher-friendly job posting(s) in your preferred cities:\n"]
    for j in jobs:
        lines.append(f"• {j['title']} — {j['company']} ({j['location']}) [{j['source']}]")
        lines.append(f"  {j['url']}\n")
    return "\n".join(lines)


def send_email(subject, body):
    msg = MIMEMultipart()
    msg["From"] = GMAIL_SENDER
    msg["To"] = RECIPIENT_EMAIL
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(GMAIL_SENDER, GMAIL_APP_PASSWORD)
        server.send_message(msg)
    print("Email sent successfully.")


def main():
    seen_ids = load_seen_jobs()
    all_jobs = []

    for query in SEARCH_QUERIES:
        all_jobs.extend(fetch_adzuna_jobs(query))
        all_jobs.extend(fetch_arbeitnow_jobs(query))

    # Deduplicate by id
    unique_jobs = {j["id"]: j for j in all_jobs}.values()

    # Score, filter senior roles, filter already-seen
    scored = [(score_job(j), j) for j in unique_jobs]
    matches = [j for score, j in scored if score > 0 and j["id"] not in seen_ids]

    # Sort best matches first
    matches.sort(key=lambda j: score_job(j), reverse=True)

    if not matches:
        print("No new matching jobs found this run.")
        return

    print(f"Found {len(matches)} new matching job(s). Sending email...")
    body = build_email_body(matches[:25])  # cap digest size
    send_email(f"Job Digest: {len(matches)} new fresher-friendly matches", body)

    seen_ids.update(j["id"] for j in matches)
    save_seen_jobs(seen_ids)


if __name__ == "__main__":
    main()

# ============== Scheduling (run this daily automatically) ==============
# Option A - Your own machine (Linux/Mac), using cron:
#   crontab -e
#   Add:  0 9 * * * /usr/bin/python3 /path/to/job_agent.py
#   (runs every day at 9 AM)
#
# Option B - GitHub Actions (free, runs in the cloud, no machine needed):
#   Create .github/workflows/job_agent.yml in a repo with this script, add
#   ADZUNA_APP_ID, ADZUNA_APP_KEY, GMAIL_SENDER, GMAIL_APP_PASSWORD,
#   RECIPIENT_EMAIL as repo Secrets, and schedule with a cron trigger.
#   Ask me and I'll write the full workflow YAML for you.
# ==========================================================================