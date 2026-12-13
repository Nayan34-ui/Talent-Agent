from src.analysis import compute_stats, is_relevant
from src.skills import extract_skills, count_skills

# Ye skill nahi hain, bas vague shabd hain
VAGUE = {"google", "ai", "data", "analytics", "business", "microsoft", "cloud", "tools", "software"}


def analyse_node(state):
    titles = state["search_plan"]["title_variants"]
    postings = state.get("postings", [])
    stats = compute_stats(postings, titles)
    relevant = [p for p in postings if is_relevant(p, titles)]

    if not relevant:
        return {
            "analysis": {**stats, "skills": [], "skills_coverage": 0},
            "run_notes": ["Analysis: no relevant postings found, skipped skill extraction"],
        }

    by_id, notes = extract_skills(relevant)
    by_id = {i: [s for s in sk if s.strip().lower() not in VAGUE] for i, sk in by_id.items()}

    analysis = {**stats,
                "skills": count_skills(by_id),
                "skills_coverage": len(by_id)}
    notes.append(f"Analysis: {stats['demand']['relevant']} relevant of {stats['demand']['fetched']} fetched postings")
    return {"analysis": analysis, "run_notes": notes}
