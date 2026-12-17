# Personal Job Searcher

A small Python job-digest script that fetches postings from the Adzuna and
Arbeitnow job-board APIs, filters for entry-level technology roles, and emails
new matches using Gmail SMTP.

## What it does

- Searches for fresher, junior, graduate, and other entry-level technology roles.
- Filters by configured Indian cities or remote location.
- Excludes roles identified as senior or requiring three or more years of
  experience.
- Scores remaining results against the configured skills and fresher keywords.
- Sends up to 25 new matches in an email digest.
- Stores seen job IDs in `seen_jobs.json` to avoid emailing the same listing
  again on later runs.

The matching is keyword-based; it is not an AI ranking system and does not
guarantee that a role is suitable.

## Requirements

- Python 3
- An Adzuna API account and app ID/key
- A Gmail account with a Google app password enabled
- Internet access

Install the only third-party Python dependency:

```powershell
python -m pip install requests
```

Arbeitnow's API is used without an API key. Adzuna credentials and Gmail
settings are read from environment variables. In PowerShell, set them for the
current terminal session (replace the example text locally; never commit real
credentials):

```powershell
$env:ADZUNA_APP_ID = "your-adzuna-app-id"
$env:ADZUNA_APP_KEY = "your-adzuna-app-key"
$env:GMAIL_SENDER = "sender@example.com"
$env:GMAIL_APP_PASSWORD = "your-gmail-app-password"
$env:RECIPIENT_EMAIL = "recipient@example.com"
```

Use a Gmail app password, not your normal account password. Do not paste secrets
into source files, commits, screenshots, or issue reports. The script contains
placeholder values when these environment variables are not configured.

## Run

From the repository folder:

```powershell
python "Personal Job Search.py"
```

If matching postings are found, the script sends an email and updates
`seen_jobs.json`. If no new matches are found, it prints a message and exits.
Keep the environment variables set in the same terminal when running it.

## Configuration

Edit the lists and settings near the top of `Personal Job Search.py` to
customize skills, preferred locations, search phrases, senior-role keywords,
and the Adzuna country code. Job-search state is stored locally in
`seen_jobs.json`.

The script sends email through Gmail SMTP and makes requests to external job
board APIs. Treat credentials and job-search state as private, and review the
job-board providers' current terms and API limits before regular use.
