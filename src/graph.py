from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from src.state import ScoutState
from src.nodes import (intake_node, clarify_node, plan_node, fetch_node,
                       broaden_node, MIN_POSTINGS, MAX_RETRIES)
from src.analysis import is_relevant
from src.analyse_node import analyse_node
from src.brief import brief_node


def guard_node(state):
    # Vague jawab ke baad bhi role/location khaali ho to assumption ke saath aage badho
    updates, notes = {}, []
    if not state.get("role", "").strip():
        updates["role"] = state.get("raw_request", "").strip() or "Unspecified role"
        notes.append(f"Assumption: role was unclear, using the original request text '{updates['role']}'")
    if not state.get("location", "").strip():
        updates["location"] = "India"
        notes.append("Assumption: location was unclear, searching all of India")
    if notes:
        updates["run_notes"] = notes
    return updates


def route_after_intake(state) -> str:
    # Decision #1: clarify ya seedha aage
    return "clarify" if state.get("needs_clarification") else "guard"


def route_after_fetch(state) -> str:
    # Decision #2: kaafi RELEVANT postings? nahi to broaden (max 2 baar)
    titles = state.get("search_plan", {}).get("title_variants", [])
    relevant = [p for p in state.get("postings", []) if is_relevant(p, titles)]
    if len(relevant) < MIN_POSTINGS and state.get("retry_count", 0) < MAX_RETRIES:
        return "broaden"
    return "analyse"


def build_graph():
    g = StateGraph(ScoutState)
    g.add_node("intake", intake_node)
    g.add_node("clarify", clarify_node)
    g.add_node("guard", guard_node)
    g.add_node("plan", plan_node)
    g.add_node("fetch", fetch_node)
    g.add_node("broaden", broaden_node)
    g.add_node("analyse", analyse_node)
    g.add_node("brief", brief_node)

    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", route_after_intake, {"clarify": "clarify", "guard": "guard"})
    g.add_edge("clarify", "guard")
    g.add_edge("guard", "plan")
    g.add_edge("plan", "fetch")
    g.add_conditional_edges("fetch", route_after_fetch, {"broaden": "broaden", "analyse": "analyse"})
    g.add_edge("broaden", "fetch")
    g.add_edge("analyse", "brief")
    g.add_edge("brief", END)
    return g.compile(checkpointer=MemorySaver())
