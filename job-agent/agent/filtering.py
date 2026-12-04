"""Eligibility filters + keyword-fit scoring (also serves as the ATS keyword check)."""
import re

NA = re.compile(r"\b(united states|usa|u\.s\.|canada|remote[- ]?(us|usa|canada)|"
                r"toronto|vancouver|montreal|montréal|ottawa|waterloo|calgary|"
                r"new york|san francisco|seattle|boston|austin|chicago|los angeles|"
                r"palo alto|mountain view|cambridge, ma|washington|denver|atlanta|"
                r", (ca|ny|wa|ma|tx|il|co|ga|va|nc|pa|nj|on|bc|qc|ab))\b|, (CA|NY|WA|MA|TX|IL|CO|GA|VA|NC|PA|NJ|ON|BC|QC|AB)\b",
                re.I)
NO_SPONSOR = re.compile(
    r"(no|not|unable to|cannot|can't|won't|will not)\W+(\w+\W+){0,4}(visa )?sponsor|"
    r"without (the need for )?(visa )?sponsorship|"
    r"must be (a )?(u\.?s\.? )?(citizen|permanent resident)|us citizen(ship)? (is )?required|"
    r"security clearance|authorized to work in the (u\.?s|united states|canada) without",
    re.I)
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-\s*\d+\s*)?(?:or more )?years?", re.I)


def required_years(text):
    ys = [int(m.group(1)) for m in YEARS.finditer(text) if int(m.group(1)) < 20]
    return min(ys) if ys else 0


def eligible(job, cfg):
    t, tgt = job.title.lower() + " ", cfg["target"]
    if any(x in t for x in tgt["exclude_title"]):
        return False, "senior title"
    if not any(x in t for x in tgt["include_title"]):
        return False, "title not early-career/ML"
    if not NA.search(job.location or "") and "remote" not in (job.location or "").lower():
        return False, "location not US/Canada"
    if tgt.get("skip_if_no_sponsorship_phrases") and NO_SPONSOR.search(job.description):
        return False, "no sponsorship / citizenship required"
    if required_years(job.description) > tgt["max_years_required"]:
        return False, f"asks {required_years(job.description)}+ years"
    return True, ""


def vocab(profile):
    v = set()
    for group in profile["skills"].values():
        v.update(s.lower() for s in group if "(" not in s)
    v.update(k.lower() for k in ["machine learning", "deep learning", "nlp", "security", "privacy", "research",
                                 "python", "pytorch", "generative ai", "neural networks", "data science"])
    return v


def jd_keywords(job, profile, cfg):
    text = (job.title + " " + job.description).lower()
    pool = vocab(profile) | {k.lower() for k in cfg["target"]["keywords_any"]}
    return sorted(k for k in pool if re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", text))


def score(job, profile, cfg):
    hits = jd_keywords(job, profile, cfg)
    s = min(100, 12 * len(hits))
    t = job.title.lower()
    if any(x in t for x in ("fellow", "new grad", "early career", "junior", "graduate", "entry")):
        s = min(100, s + 15)
    job.score, job.reasons = s, hits
    return s
