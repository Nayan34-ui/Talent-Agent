import re
from collections import Counter
from pydantic import BaseModel, Field
from src.llm import structured_llm


class PostingSkills(BaseModel):
    id: str = Field(description="The posting id, exactly as given")
    skills: list[str] = Field(
        description="Specific skills, tools or technologies named in the text. Max 12. Empty list if none are named."
    )


class SkillBatch(BaseModel):
    items: list[PostingSkills]


SKILL_PROMPT = """For each job posting below, list the specific skills, tools and
technologies that the text explicitly mentions (for example SQL, Power BI, Python).
Do not guess skills that are not written. Do not list soft skills.
Return exactly one item per posting, using its id."""

# Variant -> canonical naam (lowercase key)
ALIASES = {
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "postgre sql": "PostgreSQL",
    "powerbi": "Power BI", "power bi": "Power BI", "microsoft power bi": "Power BI",
    "ms excel": "Excel", "microsoft excel": "Excel", "excel": "Excel", "advanced excel": "Excel",
    "py": "Python", "python": "Python", "python3": "Python",
    "sql": "SQL", "mysql": "MySQL", "t-sql": "SQL", "tsql": "SQL",
    "ml": "Machine Learning", "machine learning": "Machine Learning",
    "gcp": "Google Cloud", "google cloud platform": "Google Cloud",
    "tableau": "Tableau", "aws": "AWS", "amazon web services": "AWS",
}


def canon(skill: str) -> str:
    s = re.sub(r"\s+", " ", skill.strip().lower())
    return ALIASES.get(s, skill.strip())


def extract_skills(postings: list, batch_size: int = 25):
    """Returns (skills_by_id, notes). Ek batch fail ho to baaki chalte rehte hain."""
    llm = structured_llm(SkillBatch)
    skills_by_id, notes, failed = {}, [], 0
    for i in range(0, len(postings), batch_size):
        batch = postings[i:i + batch_size]
        text = "\n\n".join(
            f"ID: {p['id']}\nTitle: {p['title']}\nText: {p['description']}" for p in batch
        )
        try:
            res = llm.invoke(f"{SKILL_PROMPT}\n\n{text}")
            valid = {p["id"] for p in batch}
            for item in res.items:
                if item.id in valid:
                    skills_by_id[item.id] = item.skills
        except Exception as e:
            failed += 1
            notes.append(f"Skill extraction failed for batch {i // batch_size + 1}: {type(e).__name__}")
    notes.append(f"Skills extracted for {len(skills_by_id)}/{len(postings)} postings "
                 f"in {-(-len(postings) // batch_size)} batch(es), {failed} failed")
    return skills_by_id, notes


def count_skills(skills_by_id: dict, top_n: int = 10) -> list:
    """Har skill ek posting me ek hi baar gini jaati hai."""
    counter = Counter()
    for skills in skills_by_id.values():
        counter.update({canon(s) for s in skills if s.strip()})
    n = len(skills_by_id)
    return [{"skill": s, "postings": c, "share": round(c / n, 2)}
            for s, c in counter.most_common(top_n)] if n else []
