from langgraph.types import interrupt
from src.llm import get_llm, structured_llm
from src.schemas import IntakeResult

INTAKE_PROMPT = """You are the intake step of a talent market research agent.
Extract the role and location from the hiring request.
Set needs_clarification=true ONLY if ambiguity would change the search results,
for example: a role with no discipline ("Engineer"), a missing location, or a
location that could mean very different things. A clear request like
"Data Analyst, Bangalore" needs no clarification.
If clarification is needed, write 1-3 short, specific questions.
Never invent details that are not in the request."""

REFINE_PROMPT = """You are the intake step of a talent market research agent.
Combine the original request with the user's answers to the clarifying questions.
Extract the final role and location. If an answer is vague, keep your best
reasonable interpretation. Set needs_clarification=false and questions=[]."""


def _details(r: IntakeResult) -> dict:
    d = {"seniority": r.seniority, "work_mode": r.work_mode, "currency": r.currency}
    return {k: v for k, v in d.items() if v}


def intake_node(state):
    llm = structured_llm(IntakeResult)
    r = llm.invoke(f"{INTAKE_PROMPT}\n\nHiring request: {state['raw_request']}")
    questions = r.questions[:3]
    needs = r.needs_clarification and len(questions) > 0
    return {
        "role": r.role,
        "location": r.location,
        "details": _details(r),
        "needs_clarification": needs,
        "questions": questions if needs else [],
        "run_notes": [f"Intake: role='{r.role}', location='{r.location}', clarification needed={needs}"],
    }


def clarify_node(state):
    # PAUSE: graph yahin ruk jaata hai. Resume pe jo value aayegi wo 'answers' me milegi.
    answers = interrupt({"questions": state["questions"]})

    qa = "\n".join(f"Q: {q}\nA: {a}" for q, a in zip(state["questions"], answers))
    llm = structured_llm(IntakeResult)
    r = llm.invoke(
        f"{REFINE_PROMPT}\n\nOriginal request: {state['raw_request']}\n\n{qa}"
    )
    return {
        "answers": answers,
        "role": r.role,
        "location": r.location,
        "details": _details(r),
        "needs_clarification": False,
        "run_notes": [f"Clarified via {len(answers)} answer(s): role='{r.role}', location='{r.location}'"],
    }


from src.schemas import SearchPlan
from src.tools import search_jobs

PLAN_PROMPT = """Make a simple job-search plan for a hiring request.
Give 2-3 realistic title variants for the role, the location, the Adzuna country
code for that location, and a date window of 30 days.
Use only the role and location given."""

MAX_TOOL_CALLS = 2


def plan_node(state):
    llm = structured_llm(SearchPlan)
    plan = llm.invoke(
        f"{PLAN_PROMPT}\n\nRole: {state['role']}\nLocation: {state['location']}\n"
        f"Details: {state.get('details', {})}"
    )
    return {
        "search_plan": plan.model_dump(),
        "run_notes": [f"Plan: titles={plan.title_variants}, where='{plan.where}', "
                      f"country='{plan.country}', last {plan.max_days_old} days"],
    }


def fetch_node(state):
    plan = state["search_plan"]
    llm = get_llm().bind_tools([search_jobs])
    msg = llm.invoke(
        f"Collect job postings for this plan using the search_jobs tool: {plan}. Use page={plan.get('page', 1)}. "
        f"Make at most {MAX_TOOL_CALLS} tool calls, using the best title variants."
    )

    seen_ids, seen_keys, postings = set(), set(), []
    for p in state.get("postings", []):
        seen_ids.add(p["id"])
        seen_keys.add((p["title"].lower(), p["company"].lower(), p["location"].lower()))
        postings.append(p)

    notes, dupes = [], 0
    if not msg.tool_calls:
        notes.append("Fetch: model made no tool call")
    for tc in msg.tool_calls[:MAX_TOOL_CALLS]:
        tc["args"] = {**tc["args"], "page": plan.get("page", 1),
                      "max_days_old": plan["max_days_old"]}
        tc["args"] = {**tc["args"], "page": plan.get("page", 1),
                      "max_days_old": plan["max_days_old"]}
        out = search_jobs.invoke(tc["args"])
        if "error" in out:
            notes.append(f"Fetch error for {tc['args']}: {out['error']}")
            continue
        for p in out["postings"]:
            key = (p["title"].lower(), p["company"].lower(), p["location"].lower())
            if p["id"] in seen_ids or key in seen_keys:
                dupes += 1
                continue
            seen_ids.add(p["id"]); seen_keys.add(key); postings.append(p)
        notes.append(f"Fetched '{tc['args'].get('what')}': {out['returned']} postings "
                     f"(cache={out['from_cache']}, available={out['total_available']})")
    notes.append(f"After dedupe: {len(postings)} postings ({dupes} duplicates removed)")
    return {"postings": postings, "run_notes": notes}


MIN_POSTINGS = 30
MAX_RETRIES = 2


def broaden_node(state):
    plan = dict(state["search_plan"])
    n = state.get("retry_count", 0) + 1
    old_days = plan["max_days_old"]
    plan["max_days_old"] = old_days * 2      # date window chaudi karo
    plan["page"] = n + 1                     # ek page aage se bhi laao
    return {
        "search_plan": plan,
        "retry_count": n,
        "run_notes": [f"Broadened search (retry {n}/{MAX_RETRIES}): only {_n_relevant(state)} "
                      f"relevant postings so far; window {old_days}->{plan['max_days_old']} days, page {plan['page']}"],
    }


from src.analysis import is_relevant


def _n_relevant(state):
    titles = state.get("search_plan", {}).get("title_variants", [])
    return sum(1 for p in state.get("postings", []) if is_relevant(p, titles))
