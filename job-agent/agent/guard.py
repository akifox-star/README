"""Anti-fabrication guardrail: generated text may not introduce facts absent from profile.yaml."""
import json
import re

NUM = re.compile(r"\d[\d,.]*%?")
BANNED = re.compile(r"\b(\d+\+?\s+years of (professional )?experience|senior|lead engineer|PhD candidate|"
                    r"green card|work authorization in|citizen)\b", re.I)


def _nums(s):
    return {n.strip(".,") for n in NUM.findall(s)}


def check(text: str, profile: dict) -> list:
    """Return list of problems (empty = OK)."""
    allowed = _nums(json.dumps(profile, ensure_ascii=False))
    problems = [f"unsupported number: {n}" for n in _nums(text) - allowed
                if n not in ("2026", "2027", "50")]
    if m := BANNED.search(text):
        problems.append(f"forbidden claim: {m.group(0)}")
    return problems


def check_skills(skills: list, profile: dict) -> list:
    known = {s.lower() for g in profile["skills"].values() for s in g}
    return [f"skill not in profile: {s}" for s in skills if s.lower() not in known]
