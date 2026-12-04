# job-agent — tailored, ATS-optimised applications (US & Canada, early-career)

Pipeline: **fetch → filter → score → tailor → render PDF → review → send**

```
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...            # optional; without it, deterministic tailoring is used
python -m agent run                     # fetch Greenhouse/Lever/Ashby + jobs_manual/, prepare up to 50 packs
python -m agent review                  # approve/skip each pack (or --all)
python -m agent send                    # DRY-RUN by default
SMTP_USER=you@gmail.com SMTP_APP_PASSWORD=xxxx python -m agent send --live
python -m agent mark-applied <text>     # after you submit a pack manually
```

## What it does
- **Sources:** public ATS job-board APIs (companies listed in `config.yaml`) plus any posting you drop in `jobs_manual/`.
- **Filters:** early-career/fellowship/junior titles, US/Canada, drops senior roles, postings requiring >2 years,
  and postings that refuse sponsorship or require citizenship/clearance.
- **ATS score:** keyword overlap between the posting and your profile; below `min_score` is skipped.
- **Tailoring:** Claude reorders experience, picks bullets (verbatim), writes the summary and a cover letter.
  A guardrail (`agent/guard.py`) rejects any invented number, skill or "N years" claim; on failure it falls back
  to deterministic tailoring. Edit **`profile.yaml`** only — it is the single source of truth.
- **Resume:** one-column, real-text PDF with standard headings (parses cleanly in Workday/Greenhouse/Lever/Taleo).
- **Cap:** 50 sent per calendar day, random delay between sends.

## What it deliberately does NOT do
Auto-submit to employer web forms. Greenhouse/Lever/Workday forms use CAPTCHAs and their terms forbid bots;
accounts get banned and applications flagged. For postings with no apply email, the agent prepares the pack
(PDF + cover letter + link) in `output/` and lists it for a ~1-minute manual submit.

## Before you run it
1. Fix `profile.yaml`: LinkedIn URL, work-authorization answers, start date (Orange internship ends Feb 2027).
2. Quality beats volume: 15–25 well-matched applications convert better than 50 weak ones; `min_score` controls this.
3. Fellowships/PhD-adjacent programs: drop the posting in `jobs_manual/` (the format is in `example.txt`).
