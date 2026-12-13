import re
import statistics
from collections import Counter
from datetime import datetime, timezone

HOURS_PER_YEAR = 2080


def _tokens(text: str) -> set:
    return set(re.findall(r"[a-z0-9+#.]+", text.lower()))


def is_relevant(posting: dict, title_variants: list) -> bool:
    # Relevant = title me kisi variant ke saare words aate hon
    title = _tokens(posting["title"])
    return any(_tokens(v) <= title for v in title_variants if v.strip())


def _age_days(created: str):
    try:
        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - dt).days
    except Exception:
        return None


def annual_salary(p: dict):
    """Ek posting ki salary ko ek hi unit (saalana) me badalta hai. Na ho to None."""
    vals = [v for v in (p.get("salary_min"), p.get("salary_max")) if v]
    if not vals:
        return None
    mid = sum(vals) / len(vals)
    if mid <= 0:
        return None
    if mid < 500:            # itni chhoti value hourly lagti hai
        mid *= HOURS_PER_YEAR
    return mid


def compute_stats(postings: list, title_variants: list) -> dict:
    relevant = [p for p in postings if is_relevant(p, title_variants)]

    ages = [a for a in (_age_days(p["created"]) for p in relevant) if a is not None]
    employers = Counter(p["company"] for p in relevant if p["company"])
    demand = {
        "fetched": len(postings),
        "relevant": len(relevant),
        "median_age_days": statistics.median(ages) if ages else None,
        "posted_last_7_days": sum(1 for a in ages if a <= 7),
        "top_employers": employers.most_common(5),
    }

    # Sirf employer ki di hui salary (Adzuna ke andaze alag gine jaate hain)
    stated = [annual_salary(p) for p in relevant if not p["salary_is_predicted"]]
    stated = [s for s in stated if s]
    predicted = sum(1 for p in relevant if p["salary_is_predicted"] and annual_salary(p))

    comp = {
        "postings_with_stated_pay": len(stated),
        "share_disclosing_pay": round(len(stated) / len(relevant), 2) if relevant else 0,
        "predicted_pay_excluded": predicted,
        "median": None, "p25": None, "p75": None,
        "period": "annual",
    }
    if len(stated) >= 2:
        q = statistics.quantiles(stated, n=4)
        comp.update(median=round(statistics.median(stated)), p25=round(q[0]), p75=round(q[2]))
    elif len(stated) == 1:
        comp["median"] = round(stated[0])

    return {"demand": demand, "compensation": comp}
