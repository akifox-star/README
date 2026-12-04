"""job-agent CLI:  fetch -> tailor -> review -> send"""
import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

import yaml

from . import filtering, mailer, render, salary, sources, tailor
from .db import DB

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"


def load():
    return (yaml.safe_load((ROOT / "config.yaml").read_text()),
            yaml.safe_load((ROOT / "profile.yaml").read_text()))


LOG = ROOT / "applications_log.csv"
FIELDS = ["time", "how", "company", "title", "location", "pay_usd", "priority", "sent_to_or_url", "pack_folder", "files"]


def log_application(r, how, files=""):
    """Append one row per application: what was sent, to whom, with which files."""
    import csv, datetime as dt
    new = not LOG.exists()
    with LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        if new:
            w.writeheader()
        w.writerow({"time": dt.datetime.now().isoformat(timespec="seconds"), "how": how, "company": r["company"],
                    "title": r["title"], "location": r["location"], "pay_usd": r["salary"] or "",
                    "priority": r["priority"], "sent_to_or_url": r["apply_email"] or r["url"],
                    "pack_folder": r["out_dir"], "files": files})


def digest_text(since_today=True):
    import csv, datetime as dt
    if not LOG.exists():
        return "No applications logged yet."
    today = dt.date.today().isoformat()
    rows = [r for r in csv.DictReader(LOG.open(encoding="utf-8")) if not since_today or r["time"].startswith(today)]
    lines = [f"Applications {'today' if since_today else 'to date'}: {len(rows)}\n"]
    for r in rows:
        pay = f" | ~${int(r['pay_usd']):,}" if r["pay_usd"] else ""
        lines.append(f"- {r['time'][11:16]} [{r['how']}] {r['company']} — {r['title']} ({r['location']}{pay})\n"
                     f"    {r['sent_to_or_url']}\n    files: {r['files']}")
    return "\n".join(lines)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]


def cmd_run(a):
    """Fetch + filter + score + tailor. Produces packs in output/; queues them for review."""
    cfg, prof = load()
    db = DB(ROOT / "agent.db")
    cap = a.limit or cfg["daily_cap"]
    seen = 0
    cands = []
    for job in sources.fetch_all(cfg):
        if db.has(job.id):
            continue
        seen += 1
        ok, why = filtering.eligible(job, cfg)
        if not ok:
            db.upsert(job, "skipped", notes=why)
            continue
        if filtering.score(job, prof, cfg) < cfg["min_score"]:
            db.upsert(job, "skipped", notes=f"score {job.score} < {cfg['min_score']}")
            continue
        job.salary = salary.annual_usd(job.description)
        floor = cfg["pay"]["min_known_usd"].get(job.region, 0)
        if job.salary and job.salary < floor:
            db.upsert(job, "skipped", notes=f"stated pay ~${job.salary:,} below {job.region} minimum")
            continue
        job.priority = salary.priority(job.score, job.salary, cfg)
        cands.append(job)
    cands.sort(key=lambda j: -j.priority)          # highest-paid, best-fit first
    made = 0
    for job in cands[:cap]:
        plan, notes = tailor.tailor(prof, job, cfg)
        d = OUT / f"{job.priority:05.1f}_{slug(job.company)}_{slug(job.title)}"
        d.mkdir(parents=True, exist_ok=True)
        render.build_resume(prof, plan, d / f"{slug(prof['contact']['name'])}_Resume.pdf")
        (d / "cover_letter.txt").write_text(plan["cover_letter"], encoding="utf-8")
        pay = f"~${job.salary:,}/yr (USD)" if job.salary else "not stated"
        (d / "job.txt").write_text(f"{job.title} | {job.company} | {job.location}\n{job.url}\n"
                                   f"pay: {pay}\napply email: {job.apply_email or '-'}\nATS keywords matched: "
                                   f"{', '.join(job.reasons)}\nnotes: {'; '.join(notes)}\n\n{job.description}",
                                   encoding="utf-8")
        (d / "plan.json").write_text(json.dumps({"subject": plan["email_subject"]}))
        db.upsert(job, "approved" if cfg["auto_approve"] else "pending", str(d), notes)
        made += 1
        print(f"[prio {job.priority:5.1f} | fit {job.score:3d} | {pay:>20}] {job.company} — {job.title}  ({job.location})")
    skipped_over_cap = max(0, len(cands) - cap)
    if skipped_over_cap:
        print(f"({skipped_over_cap} lower-priority matches left for the next run)")
    print(f"\nscanned {seen} new postings, prepared {made}. Next: `review`, then `send`.")


def cmd_review(a):
    db = DB(ROOT / "agent.db")
    for r in db.rows("pending"):
        print(f"\n{r['priority']:5.1f}  ${r['salary']:,}  {r['company']} — {r['title']}  [{r['location']}]\n     {r['url'] or r['apply_email']}\n     {r['out_dir']}")
        if a.all:
            db.set_status(r["id"], "approved")
            continue
        ans = input("     approve? [y/N/q] ").strip().lower()
        if ans == "q":
            break
        db.set_status(r["id"], "approved" if ans == "y" else "skipped")


def cmd_send(a):
    """Email approved packs that publish an apply address (cap-limited); list the rest for manual submit."""
    cfg, prof = load()
    live = a.live and not cfg["dry_run"] or a.live
    db = DB(ROOT / "agent.db")
    room = cfg["daily_cap"] - db.sent_today()
    print(f"daily cap {cfg['daily_cap']}, already done today {cfg['daily_cap'] - room}, room {room}. "
          f"{'LIVE' if live else 'DRY-RUN (no emails sent)'}")
    manual = []
    for r in db.rows("approved"):
        d = Path(r["out_dir"])
        if not r["apply_email"]:
            manual.append(r)
            continue
        if room <= 0:
            print("daily cap reached — remaining approved packs wait until tomorrow")
            break
        class J: pass
        j = J(); j.apply_email = r["apply_email"]
        plan = {"email_subject": json.loads((d / "plan.json").read_text())["subject"],
                "cover_letter": (d / "cover_letter.txt").read_text(encoding="utf-8")}
        files = list(d.glob("*.pdf"))
        if live:
            mailer.send(cfg, prof, j, plan, files)
            db.set_status(r["id"], "sent")
            log_application(r, "emailed", ", ".join(f.name for f in files) + ", cover_letter.txt")
            time.sleep(random.uniform(*cfg["send_delay_seconds"]))
        room -= 1
        print(f"{'sent' if live else 'would send'} -> {r['apply_email']}  ({r['company']} — {r['title']})")
    if live:
        body = digest_text()
        print("\n" + body)
        try:
            mailer.send_digest(cfg, prof["contact"]["email"], "Job agent — applications sent today", body)
            print(f"digest emailed to {prof['contact']['email']}")
        except Exception as e:
            print(f"[warn] digest email failed: {e}")
    if manual:
        print("\nSubmit these yourself on the employer site (pack is ready in each folder):")
        for r in manual:
            print(f"  [{r['priority']:5.1f}] {r['company']} — {r['title']}\n        {r['url']}\n        {r['out_dir']}")
        print("\nAfter submitting, mark them:  python -m agent mark-applied <id-substring>")


def cmd_mark(a):
    db = DB(ROOT / "agent.db")
    for r in db.rows("approved"):
        if a.match.lower() in (r["id"] + r["company"] + r["title"]).lower():
            db.set_status(r["id"], "applied")
            log_application(r, "manual-portal", "resume pdf, cover_letter.txt")
            print("marked applied:", r["company"], r["title"])


def cmd_report(a):
    """Print (and optionally email to yourself) what has been applied to."""
    text = digest_text(since_today=not a.all)
    print(text)
    if a.email:
        cfg, prof = load()
        mailer.send_digest(cfg, prof["contact"]["email"], "Job agent — application report", text)
        print(f"emailed to {prof['contact']['email']}")


def cmd_tailor_one(a):
    """Tailor to a single posting file/text without touching the queue (handy for testing)."""
    cfg, prof = load()
    p = Path(a.file)
    head, _, body = p.read_text(encoding="utf-8").partition("\n")
    t, c, l, u = ([x.strip() for x in head.split("|")] + [""] * 4)[:4]
    from .models import Job
    job = Job(f"manual:{p.stem}", t, c, l, u, body, "manual", sources.find_apply_email(body))
    filtering.score(job, prof, cfg)
    plan, notes = tailor.tailor(prof, job, cfg)
    out = OUT / f"test_{slug(c)}_{slug(t)}"
    render.build_resume(prof, plan, out / "Resume.pdf")
    (out / "cover_letter.txt").write_text(plan["cover_letter"], encoding="utf-8")
    print(f"score {job.score}; keywords: {job.reasons}\nnotes: {notes}\nwrote {out}")


def main():
    p = argparse.ArgumentParser(prog="agent")
    sub = p.add_subparsers(required=True)
    s = sub.add_parser("run"); s.add_argument("--limit", type=int); s.set_defaults(f=cmd_run)
    s = sub.add_parser("review"); s.add_argument("--all", action="store_true"); s.set_defaults(f=cmd_review)
    s = sub.add_parser("send"); s.add_argument("--live", action="store_true"); s.set_defaults(f=cmd_send)
    s = sub.add_parser("mark-applied"); s.add_argument("match"); s.set_defaults(f=cmd_mark)
    s = sub.add_parser("report"); s.add_argument("--all", action="store_true"); s.add_argument("--email", action="store_true"); s.set_defaults(f=cmd_report)
    s = sub.add_parser("tailor-one"); s.add_argument("file"); s.set_defaults(f=cmd_tailor_one)
    a = p.parse_args()
    a.f(a)
