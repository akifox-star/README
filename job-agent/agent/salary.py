"""Extract a pay range from a posting and rank by it. Returns annualised USD midpoint (0 = unknown)."""
import re

CAD_TO_USD = 0.73
GBP_TO_USD = 1.27
EUR_TO_USD = 1.08
CUR = r"(CA\$|C\$|CAD|US\$|USD|GBP|EUR|\$|£|€)"
NUM = r"(\d{2,3}(?:,\d{3})+|\d{2,3}(?:\.\d+)?\s?[kK]|\d{2,3}(?:\.\d{2})?)"
RANGE = re.compile(CUR + r"\s?" + NUM + r"(?:\s?(?:CAD|USD))?\s*(?:-|–|—|to)\s*(?:CA\$|C\$|US\$|GBP|EUR|\$|£|€)?\s?" + NUM
                   + r"(?:\s?(CAD|USD|GBP|EUR))?", re.I)


def _n(s):
    s = s.replace(",", "").strip().lower()
    return float(s[:-1]) * 1000 if s.endswith("k") else float(s)


def annual_usd(text):
    best = 0.0
    for m in RANGE.finditer(text or ""):
        lo, hi = _n(m.group(2)), _n(m.group(3))
        ctx = (m.group(1) + (m.group(4) or "") + text[max(0, m.start() - 40): m.end() + 40]).lower()
        if "hour" in ctx or "/hr" in ctx:
            lo, hi = lo * 2080, hi * 2080
        if not 30_000 <= (lo + hi) / 2 <= 600_000 or hi < lo:
            continue
        mid = (lo + hi) / 2
        if re.search(r"cad|c\$|ca\$|canad", ctx):
            mid *= CAD_TO_USD
        elif re.search(r"£|gbp", ctx):
            mid *= GBP_TO_USD
        elif re.search(r"€|eur", ctx):
            mid *= EUR_TO_USD
        best = max(best, mid)   # postings often list several location tiers: take the best
    return int(best)


def priority(score, salary, cfg):
    """Blend fit and pay. Unknown pay gets a neutral value so it is not buried."""
    p = cfg.get("pay", {})
    ref = p.get("neutral_usd", 120_000)
    pay = salary or ref
    pay_pts = max(0, min(100, (pay - 60_000) / 1_400))   # 60k->0, 200k->100
    w = p.get("weight", 0.6)
    return round((1 - w) * score + w * pay_pts, 1)
