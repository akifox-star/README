"""Per-job tailoring. LLM picks/reorders VERBATIM profile bullets and writes summary + cover letter;
guardrail rejects fabrication; deterministic fallback works with no API key."""
import json
import os
import re

from . import guard
from .filtering import jd_keywords

SYSTEM = """You tailor a candidate's application to one job posting. Rules:
- Use ONLY facts in the candidate profile JSON. Never invent employers, numbers, tools, degrees or years of experience.
- Do not claim work authorization. Do not claim skills absent from the profile.
- Mirror the job's own terminology where the profile truthfully supports it (ATS keyword match).
- Return ONLY JSON: {"summary": str (<=55 words), "experience_order": [experience ids, most relevant first],
  "bullets": {experience_id: [bullet indices to keep, most relevant first]}, "skills_order": [skill strings
  taken verbatim from the profile, most relevant first, max 24], "cover_letter": str (3 short paragraphs,
  <=230 words, plain text, no placeholders), "email_subject": str}"""


def _tokens(s):
    return set(re.findall(r"[a-z][a-z+#.-]{2,}", s.lower()))


def deterministic(profile, job, cfg):
    jd = _tokens(job.title + " " + job.description)
    def rel(t): return len(_tokens(t) & jd)
    exp = sorted(profile["experience"], key=lambda e: -sum(rel(b) for b in e["bullets"]))
    bullets = {e["id"]: sorted(range(len(e["bullets"])), key=lambda i: -rel(e["bullets"][i])) for e in exp}
    skills = [s for g in profile["skills"].values() for s in g if "(" not in s]
    skills.sort(key=lambda s: -(s.lower() in (job.title + job.description).lower()))
    return {
        "summary": profile["default_summary"].strip(),
        "experience_order": [e["id"] for e in exp], "bullets": bullets, "skills_order": skills,
        "cover_letter": (
            f"Dear {job.company} hiring team,\n\n"
            f"I am applying for the {job.title} position. I hold an MSc in Artificial Intelligence and have "
            f"worked at Orange Innovation on machine-learning research and engineering, including "
            f"diffusion-model watermarking and vertical federated learning.\n\n"
            f"My background in {', '.join(jd_keywords(job, profile, cfg)[:5]) or 'applied machine learning'} "
            f"matches the focus of this role, and my CV details concrete results.\n\n"
            f"I would welcome the chance to discuss how I can contribute.\n\nBest regards,\n{profile['contact']['name']}"),
        "email_subject": f"Application — {job.title} — {profile['contact']['name']}",
    }


PRESETS = {   # OpenAI-compatible endpoints; check the provider docs if a model name has changed
    "deepseek": ("https://api.deepseek.com", "deepseek-chat", "DEEPSEEK_API_KEY"),
    "qwen": ("https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "qwen-plus", "DASHSCOPE_API_KEY"),
    "kimi": ("https://api.moonshot.ai/v1", "kimi-k2-0905-preview", "MOONSHOT_API_KEY"),
    "glm": ("https://open.bigmodel.cn/api/paas/v4", "glm-4-plus", "ZHIPU_API_KEY"),
}


def _user_payload(profile, job):
    return json.dumps({"profile": profile, "job": {"title": job.title, "company": job.company,
                       "location": job.location, "description": job.description[:9000]}}, ensure_ascii=False)


def _parse(raw):
    return json.loads(raw[raw.index("{"): raw.rindex("}") + 1])


def key_env(cfg):
    prov = cfg["llm"].get("provider", "anthropic")
    return "ANTHROPIC_API_KEY" if prov == "anthropic" else cfg["llm"].get("key_env") or PRESETS[prov][2]


def llm(profile, job, cfg):
    l = cfg["llm"]
    prov = l.get("provider", "anthropic")
    if prov == "anthropic":
        import anthropic
        msg = anthropic.Anthropic().messages.create(
            model=l["model"], max_tokens=3000, system=SYSTEM,
            messages=[{"role": "user", "content": _user_payload(profile, job)}])
        return _parse(msg.content[0].text)
    import requests
    base, default_model, _ = PRESETS.get(prov, (l.get("base_url"), l.get("model"), ""))
    r = requests.post(base.rstrip("/") + "/chat/completions", timeout=120,
                      headers={"Authorization": "Bearer " + os.environ[key_env(cfg)]},
                      json={"model": l.get("model") or default_model, "temperature": 0.3,
                            "messages": [{"role": "system", "content": SYSTEM},
                                         {"role": "user", "content": _user_payload(profile, job)}]})
    r.raise_for_status()
    return _parse(r.json()["choices"][0]["message"]["content"])


def tailor(profile, job, cfg):
    """Returns (plan, notes). Falls back to deterministic if LLM unavailable or fails the guardrail."""
    notes = []
    plan = None
    if cfg["llm"]["enabled"] and os.environ.get(key_env(cfg)):
        try:
            plan = llm(profile, job, cfg)
            ids = {e["id"] for e in profile["experience"]}
            problems = (guard.check(plan["summary"] + " " + plan["cover_letter"], profile)
                        + guard.check_skills(plan["skills_order"], profile))
            if set(plan["experience_order"]) - ids:
                problems.append("unknown experience id")
            if problems:
                notes += ["LLM output rejected: " + "; ".join(problems)]
                plan = None
        except Exception as e:
            notes.append(f"LLM failed: {e}")
    if plan is None:
        plan = deterministic(profile, job, cfg)
        notes.append("used deterministic tailoring")
    return plan, notes
