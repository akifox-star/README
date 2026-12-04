from dataclasses import dataclass, field


@dataclass
class Job:
    id: str            # stable: "<source>:<company>:<native id>"
    title: str
    company: str
    location: str
    url: str
    description: str   # plain text
    source: str = "manual"
    apply_email: str = ""
    score: int = 0
    reasons: list = field(default_factory=list)
