from typing import Optional
from pydantic import BaseModel, Field


class IntakeResult(BaseModel):
    role: str = Field(description="Job title, e.g. 'Data Analyst'. Empty string if unclear.")
    location: str = Field(description="City/state/country. Empty string if unclear.")
    seniority: Optional[str] = Field(default=None, description="e.g. junior, senior, if mentioned")
    work_mode: Optional[str] = Field(default=None, description="remote, on-site or hybrid, if mentioned")
    currency: Optional[str] = Field(default=None, description="e.g. INR, USD, if mentioned")
    needs_clarification: bool = Field(description="True only if the request is too ambiguous to search well")
    questions: list[str] = Field(default_factory=list, description="1-3 short clarifying questions, empty if clear")


class SearchPlan(BaseModel):
    title_variants: list[str] = Field(description="2-3 common job title variants to search, best first")
    where: str = Field(description="City or region to search")
    country: str = Field(description="Adzuna country code in lowercase, e.g. 'in', 'us', 'gb'")
    max_days_old: int = Field(default=30, description="Only postings newer than this many days")
    target_postings: int = Field(default=100, description="How many postings we want")


from typing import Literal


class BriefText(BaseModel):
    """Brief ka wo hissa jo LLM likhta hai. Numbers isme nahi hote."""
    summary: str = Field(description="2-3 sentences on the market for this role and location, using only the facts given")
    recommended_title: str = Field(description="One job title to advertise, chosen from the title variants given")
    outlook: Literal["Favourable", "Competitive", "Hard to fill"]
    outlook_reason: str = Field(description="One line reason, using only the facts given")
