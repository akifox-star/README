import mimetypes
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path


def send(cfg, profile, job, plan, files):
    s = cfg["smtp"]
    user, pw = os.environ[s["user_env"]], os.environ[s["pass_env"]]
    m = EmailMessage()
    m["From"] = f"{s['from_name']} <{user}>"
    m["To"] = job.apply_email
    m["Subject"] = plan["email_subject"]
    m["Reply-To"] = profile["contact"]["email"]
    m.set_content(plan["cover_letter"])
    for f in files:
        f = Path(f)
        mt, _ = mimetypes.guess_type(f.name)
        a, b = (mt or "application/octet-stream").split("/")
        m.add_attachment(f.read_bytes(), maintype=a, subtype=b, filename=f.name)
    with smtplib.SMTP(s["host"], s["port"]) as srv:
        srv.starttls()
        srv.login(user, pw)
        srv.send_message(m)


def send_digest(cfg, to, subject, body):
    """Plain-text report to the candidate's own inbox."""
    s = cfg["smtp"]
    user, pw = os.environ[s["user_env"]], os.environ[s["pass_env"]]
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = f"{s['from_name']} <{user}>", to, subject
    m.set_content(body)
    with smtplib.SMTP(s["host"], s["port"]) as srv:
        srv.starttls()
        srv.login(user, pw)
        srv.send_message(m)
