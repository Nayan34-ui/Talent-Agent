import json, os
from typing import Literal
from pydantic import BaseModel
from src.llm import structured_llm
from src.schemas import BriefText

CURRENCY = {"in": "INR", "us": "USD", "gb": "GBP", "ca": "CAD", "au": "AUD", "sg": "SGD"}


class Insight(BaseModel):
    statement: str
    confidence: Literal["High", "Medium", "Low"]
    postings_behind: int


class Recommendations(BaseModel):
    job_title: str
    salary_band: str
    top_skills: list[str]


class HiringOutlook(BaseModel):
    rating: Literal["Favourable", "Competitive", "Hard to fill"]
    reason: str


class MarketBrief(BaseModel):
    role: str
    location: str
    summary: str
    insights: list[Insight]
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    run_notes: list[str]


def confidence(n: int, cap: str = None) -> str:
    # High: 30+ postings, Medium: 10-29, Low: 10 se kam
    c = "High" if n >= 30 else "Medium" if n >= 10 else "Low"
    return "Medium" if (cap == "Medium" and c == "High") else c


def build_insights(a: dict, cur: str) -> list:
    d, c, skills, cov = a["demand"], a["compensation"], a["skills"], a["skills_coverage"]
    n = d["relevant"]
    out = [Insight(
        statement=(f"{n} relevant postings found; {d['posted_last_7_days']} were posted in the last 7 days"
                   + (f"; median posting age is {d['median_age_days']:.0f} days" if d["median_age_days"] is not None else "")),
        confidence=confidence(n), postings_behind=n)]

    if d["top_employers"]:
        total = sum(cnt for _, cnt in d["top_employers"])
        names = ", ".join(f"{e} ({cnt})" for e, cnt in d["top_employers"])
        out.append(Insight(statement=f"Most active employers: {names}",
                           confidence=confidence(n), postings_behind=n))

    k = c["postings_with_stated_pay"]
    out.append(Insight(
        statement=f"{c['share_disclosing_pay'] * 100:.0f}% of relevant postings state pay ({k} of {n})",
        confidence=confidence(n), postings_behind=n))

    if c["median"]:
        band = f" (middle 50%: {cur} {c['p25']:,} to {c['p75']:,})" if c["p25"] and c["p75"] else ""
        out.append(Insight(
            statement=f"Median stated pay is {cur} {c['median']:,} per year{band}. Pay predicted by Adzuna is excluded",
            confidence=confidence(k), postings_behind=k))

    if skills:
        text = ", ".join(f"{s['skill']} ({s['postings']})" for s in skills[:5])
        # Description kata hua hota hai, isliye skills ka confidence Medium se upar nahi jaata
        out.append(Insight(statement=f"Most requested skills (postings mentioning each, out of {cov} analysed): {text}",
                           confidence=confidence(cov, cap="Medium"), postings_behind=cov))
    return out


BRIEF_PROMPT = """You write the text part of a talent market brief for a client.
Use ONLY the facts below. Do not add any number that is not in the facts.
- summary: 2-3 sentences on the market for this role and location.
- recommended_title: pick one of the title variants.
- outlook: Favourable, Competitive or Hard to fill, judged from the demand and pay signals only.
  We have no data on talent supply, so keep the reason modest and say so if the evidence is thin.
- outlook_reason: one line.

FACTS:
"""


def brief_node(state):
    a, plan = state["analysis"], state["search_plan"]
    cur = CURRENCY.get(plan.get("country", "").lower(), "local currency")
    d, c = a["demand"], a["compensation"]
    top_skills = [s["skill"] for s in a["skills"][:5]]
    band = (f"{cur} {c['p25']:,} to {c['p75']:,} per year" if c.get("p25") and c.get("p75")
            else "Not enough stated pay to suggest a band")

    if d["relevant"] == 0:
        text = BriefText(summary="No relevant postings were found, so no market view can be given.",
                         recommended_title=plan["title_variants"][0],
                         outlook="Competitive",
                         outlook_reason="Placeholder rating: there was no evidence either way.")
    else:
        facts = {
            "role": state["role"], "location": state["location"],
            "title_variants": plan["title_variants"],
            "relevant_postings": d["relevant"], "posted_last_7_days": d["posted_last_7_days"],
            "median_age_days": d["median_age_days"], "top_employers": d["top_employers"],
            "share_disclosing_pay": c["share_disclosing_pay"], "median_pay": c["median"],
            "pay_band": band, "top_skills": a["skills"][:5],
        }
        text = structured_llm(BriefText).invoke(BRIEF_PROMPT + json.dumps(facts, indent=2, default=str))

    notes = []
    if state.get("questions"):
        for q, ans in zip(state["questions"], state.get("answers", [])):
            notes.append(f"Asked: {q} -> Answered: {ans}")
    else:
        notes.append("No clarifying questions were needed")
    notes += state.get("run_notes", [])
    notes += [
        f"Postings analysed: {d['relevant']} relevant of {d['fetched']} fetched; search retries used: {state.get('retry_count', 0)}",
        f"Assumptions: pay is annual in {cur}; hourly-looking values were converted at 2080 hours/year; "
        "Adzuna-predicted salaries are excluded; skills come from the shortened description text only",
    ]

    brief = MarketBrief(
        role=state["role"], location=state["location"], summary=text.summary,
        insights=build_insights(a, cur),
        recommendations=Recommendations(job_title=text.recommended_title, salary_band=band, top_skills=top_skills),
        hiring_outlook=HiringOutlook(rating=text.outlook, reason=text.outlook_reason),
        run_notes=notes,
    )
    return {"brief": brief.model_dump()}


def to_markdown(b: MarketBrief) -> str:
    lines = [f"# Talent Market Brief: {b.role}, {b.location}", "", "## Summary", b.summary, "", "## Insights"]
    lines += [f"- **[{i.confidence}]** {i.statement} _(based on {i.postings_behind} postings)_" for i in b.insights]
    r = b.recommendations
    lines += ["", "## Recommendations",
              f"- **Job title:** {r.job_title}", f"- **Salary band:** {r.salary_band}",
              f"- **Lead the job description with:** {', '.join(r.top_skills) or 'n/a'}",
              "", "## Hiring outlook", f"**{b.hiring_outlook.rating}**: {b.hiring_outlook.reason}",
              "", "## Run notes"]
    lines += [f"- {n}" for n in b.run_notes]
    return "\n".join(lines)


def save_outputs(brief: dict, folder: str):
    os.makedirs(folder, exist_ok=True)
    b = MarketBrief(**brief)
    with open(os.path.join(folder, "brief.json"), "w") as f:
        f.write(b.model_dump_json(indent=2))
    with open(os.path.join(folder, "brief.md"), "w") as f:
        f.write(to_markdown(b))


BRIEF_PROMPT = """You write the text part of a talent market brief for a client.
Use ONLY the facts below. Do not add any number that is not in the facts.
- summary: 2-3 sentences on the market for this role and location.
- recommended_title: pick one of the title variants.
- outlook: choose using this rubric, and remember we have NO data on how many candidates exist:
    * Hard to fill: many recent postings and many employers competing, or pay that is high relative to the role.
    * Competitive: a steady flow of recent postings from several employers.
    * Favourable: few postings, or mostly old postings, which means little competition for candidates.
  Low demand means LESS competition for talent, so it points to Favourable, never to Hard to fill.
- outlook_reason: one line that matches the chosen outlook and cites a fact given below.
  Say plainly that the rating comes from demand and pay signals only, not from candidate supply.

FACTS:
"""
