"""Fetch postings from public ATS job-board APIs (Greenhouse, Lever, Ashby) and a manual folder."""
import html
import re
from pathlib import Path

import requests

from .models import Job

UA = {"User-Agent": "personal-job-search-agent/1.0"}
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def strip_html(s: str) -> str:
    s = html.unescape(s or "")
    s = re.sub(r"<(br|/p|/li|/h\d)\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"[ \t]+", " ", s).strip()


def find_apply_email(text: str) -> str:
    for m in EMAIL_RE.findall(text):
        if not re.match(r"(noreply|no-reply|donotreply)", m, re.I):
            return m
    return ""


def _get(url):
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    return r.json()


def greenhouse(slug):
    for j in _get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true&pay_transparency=true").get("jobs", []):
        d = strip_html(j.get("content", ""))
        for r in j.get("pay_input_ranges") or []:
            d += f"\nPay range: ${int(r['min_cents'])//100:,} - ${int(r['max_cents'])//100:,} {r.get('currency_type', 'USD')}"
        yield Job(f"gh:{slug}:{j['id']}", j["title"], slug, (j.get("location") or {}).get("name", ""),
                  j["absolute_url"], d, "greenhouse", find_apply_email(d))


def lever(slug):
    for j in _get(f"https://api.lever.co/v0/postings/{slug}?mode=json"):
        d = j.get("descriptionPlain", "") + "\n" + "\n".join(
            l.get("text", "") + " " + strip_html(l.get("content", "")) for l in j.get("lists", []))
        sr = j.get("salaryRange") or {}
        if sr.get("min"):
            d += f"\nPay range: ${int(sr['min']):,} - ${int(sr['max']):,} {sr.get('currency', 'USD')}"
        yield Job(f"lv:{slug}:{j['id']}", j["text"], slug, (j.get("categories") or {}).get("location", ""),
                  j["hostedUrl"], d, "lever", find_apply_email(d))


def ashby(slug):
    for j in _get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true").get("jobs", []):
        d = j.get("descriptionPlain") or strip_html(j.get("descriptionHtml", ""))
        c = (j.get("compensation") or {}).get("scrapeableCompensationSalarySummary")
        if c:
            d += f"\nPay range: {c}"
        yield Job(f"ab:{slug}:{j['id']}", j["title"], slug, j.get("location", ""),
                  j.get("jobUrl", ""), d, "ashby", find_apply_email(d))


def manual(folder):
    """File format: line 1 'title | company | location | url-or-email', rest = description."""
    for p in sorted(Path(folder).glob("*.txt")):
        head, _, body = p.read_text(encoding="utf-8").partition("\n")
        parts = [x.strip() for x in head.split("|")] + [""] * 4
        title, company, loc, target = parts[:4]
        email = target if "@" in target else find_apply_email(body)
        yield Job(f"manual:{p.stem}", title, company, loc, "" if "@" in target else target, body, "manual", email)


def fetch_all(cfg, log=print):
    src = cfg["sources"]
    for kind, fn in (("greenhouse", greenhouse), ("lever", lever), ("ashby", ashby)):
        for slug in src.get(kind, []):
            try:
                yield from fn(slug)
            except Exception as e:  # one dead board must not stop the run
                log(f"[warn] {kind}/{slug}: {e}")
    if src.get("manual_dir"):
        yield from manual(src["manual_dir"])
