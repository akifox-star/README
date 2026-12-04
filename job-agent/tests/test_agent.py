import yaml
from pathlib import Path
from agent import filtering, guard, tailor, render
from agent.models import Job

R = Path(__file__).resolve().parent.parent
cfg = yaml.safe_load((R / "config.yaml").read_text())
prof = yaml.safe_load((R / "profile.yaml").read_text())
J = lambda title, loc, desc="machine learning pytorch research": Job("x", title, "Co", loc, "u", desc)


def test_filters():
    assert filtering.eligible(J("ML Engineer, New Grad", "Toronto, ON"), cfg)[0]
    assert filtering.eligible(J("Research Fellow", "Remote - US"), cfg)[0]
    assert not filtering.eligible(J("Senior ML Engineer", "New York, NY"), cfg)[0]
    assert not filtering.eligible(J("ML Engineer, New Grad", "London, UK"), cfg)[0]
    assert not filtering.eligible(J("ML Engineer, New Grad", "Austin, TX", "We cannot sponsor visas."), cfg)[0]
    assert not filtering.eligible(J("ML Engineer, Junior", "Austin, TX", "Requires 5+ years of experience"), cfg)[0]


def test_guard_blocks_fabrication():
    assert guard.check("Built a pipeline reaching 79% accuracy", prof) == []
    assert guard.check("Achieved 99% accuracy with 7 years of experience", prof)
    assert guard.check_skills(["PyTorch", "Kubernetes"], prof) == ["skill not in profile: Kubernetes"]


def test_tailor_and_render(tmp_path):
    job = J("ML Research Engineer, New Grad", "Toronto, ON", "federated learning diffusion privacy")
    plan, _ = tailor.tailor(prof, job, {**cfg, "llm": {"enabled": False, "model": ""}})
    assert guard.check(plan["cover_letter"] + plan["summary"], prof) == []
    render.build_resume(prof, plan, tmp_path / "r.pdf")
    from pypdf import PdfReader
    pdf = PdfReader(tmp_path / "r.pdf")
    assert len(pdf.pages) == 1
    assert "EXPERIENCE" in pdf.pages[0].extract_text()


def test_salary_and_priority():
    from agent import salary
    assert salary.annual_usd("Pay range: $120,000 - $160,000 USD") == 140000
    assert salary.annual_usd("Salary $130k–$150k") == 140000
    assert salary.annual_usd("CAD $100,000 - $120,000") == int(110000 * 0.73)
    assert salary.annual_usd("$50 - $70 per hour") == 124800
    assert salary.annual_usd("no pay listed") == 0
    assert salary.priority(60, 180000, cfg) > salary.priority(90, 100000, cfg)   # pay outranks fit
    assert salary.priority(60, 0, cfg) > salary.priority(60, 80000, cfg)         # unknown beats low


def test_regions_and_currency():
    from agent import salary
    for loc, reg in [("London, UK", "UK"), ("Zürich, Switzerland", "Europe"), ("Paris, France", "Europe"),
                     ("Toronto, ON", "Canada"), ("Austin, TX", "US"), ("Remote - UK", "UK"), ("Bangalore, India", "")]:
        assert filtering.region_of(loc) == reg, loc
    assert filtering.eligible(J("ML Engineer, Graduate", "London, UK"), cfg)[0]
    assert filtering.eligible(J("ML Engineer, Graduate", "Berlin, Germany"), cfg)[0]
    assert not filtering.eligible(J("ML Engineer, Graduate", "Bangalore, India"), cfg)[0]
    assert not filtering.eligible(J("ML Engineer, Graduate", "London, UK", "You must have the right to work in the UK."), cfg)[0]
    assert salary.annual_usd("Salary £60,000 - £80,000") == int(70000 * 1.27)
    assert salary.annual_usd("Gehalt €55,000 - €75,000") == int(65000 * 1.08)
