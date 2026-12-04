"""Eligibility filters + keyword-fit scoring (also serves as the ATS keyword check)."""
import re

US_STATES = "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split()
REGIONS = {
    "Canada": re.compile(r"\b(canada|toronto|vancouver|montr[eé]al|ottawa|waterloo|calgary|edmonton|quebec|"
                         r"ontario|british columbia|alberta)\b|,\s?(ON|BC|QC|AB)\b", re.I),
    "UK": re.compile(r"\b(united kingdom|uk|england|scotland|wales|london|cambridge, uk|oxford|manchester|"
                     r"edinburgh|bristol|belfast|leeds)\b", re.I),
    "Europe": re.compile(r"\b(europe|emea|germany|berlin|munich|france|paris|netherlands|amsterdam|spain|"
                         r"madrid|barcelona|ireland|dublin|switzerland|zurich|z[uü]rich|geneva|lausanne|sweden|"
                         r"stockholm|denmark|copenhagen|norway|oslo|finland|helsinki|austria|vienna|belgium|"
                         r"brussels|italy|milan|portugal|lisbon|poland|warsaw|czech|prague|estonia|tallinn)\b", re.I),
    "US": re.compile(r"(?i:\b(united states|usa|u\.s\.|(us|usa)\W+remote|remote\W+(in\W+)?(the\W+)?(us|usa|u\.s\.|united states)\b|new york|san francisco|seattle|"
                     r"boston|austin|chicago|los angeles|palo alto|mountain view|denver|atlanta|washington)\b)|"
                     r",\s?(" + "|".join(US_STATES) + r")\b"),
}


def region_of(location):
    loc = location or ""
    for name in ("Canada", "UK", "Europe", "US"):   # most specific first
        if REGIONS[name].search(loc):
            return name
    return ""


NO_SPONSOR = re.compile(
    r"(no|not|unable to|cannot|can't|won't|will not)\W+(\w+\W+){0,4}(visa )?sponsor|"
    r"without (the need for )?(visa )?sponsorship|"
    r"must be (a )?(u\.?s\.? )?(citizen|permanent resident)|us citizen(ship)? (is )?required|"
    r"security clearance|authorized to work in the (u\.?s|united states|canada) without|"
    r"(right|eligib\w+|authori[sz]\w+|permit)\W+(\w+\W+){0,3}to work in the (uk|united kingdom|eu|european union|eea|ireland|germany|netherlands|france)|"
    r"(eu|eea|uk|swiss) (citizens?|nationals?) only|(british|irish|eu) citizens?(hip)? (is )?required",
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
    job.region = region_of(job.location)
    if job.region not in tgt["regions"]:
        return False, "region not targeted"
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
