import os
import uuid
import streamlit as st

# Streamlit Cloud me keys secrets se aati hain
for k in ("GROQ_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
    try:
        if k in st.secrets:
            os.environ[k] = str(st.secrets[k]).strip()
    except Exception:
        pass

from langgraph.types import Command
from src.graph import build_graph
from src.brief import MarketBrief, to_markdown

st.set_page_config(page_title="Talent Market Scout", page_icon="🔎")
st.title("Talent Market Scout")
st.caption("Enter a hiring request. The agent may ask a few questions, "
           "then writes a market brief from real job postings (Adzuna).")
st.info("The Adzuna key has a small call limit, so a new request can fail "
        "once the limit is used up.")


@st.cache_resource
def get_graph():
    return build_graph()


graph = get_graph()
ss = st.session_state
ss.setdefault("stage", "idle")


def handle(out):
    if "__interrupt__" in out:
        ss.questions = out["__interrupt__"][0].value["questions"]
        ss.stage = "asking"
    else:
        ss.result = out
        ss.stage = "done"


# 1. Request
if ss.stage in ("idle", "done"):
    request = st.text_input("Hiring request", placeholder="e.g. Data Analyst, Bangalore")
    if st.button("Run agent") and request.strip():
        ss.result = None
        ss.cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}
        ok = True
        with st.spinner("Searching postings and analysing..."):
            try:
                handle(graph.invoke({"raw_request": request.strip(), "retry_count": 0}, ss.cfg))
            except Exception as e:
                ok = False
                ss.stage = "idle"
                st.error(f"The run failed: {type(e).__name__}. "
                         "This can happen if the API call limit is used up.")
        if ok:
            st.rerun()

# 2. Pause: agent asks, user answers, graph resumes on the same thread
if ss.stage == "asking":
    st.subheader("The agent needs a few details")
    with st.form("answers"):
        answers = [st.text_input(q, key=f"ans{i}") for i, q in enumerate(ss.questions)]
        submitted = st.form_submit_button("Resume")
    if submitted:
        ok = True
        with st.spinner("Resuming..."):
            try:
                resume = [a.strip() or "(no answer)" for a in answers]
                handle(graph.invoke(Command(resume=resume), ss.cfg))
            except Exception as e:
                ok = False
                ss.stage = "idle"
                st.error(f"The run failed: {type(e).__name__}.")
        if ok:
            st.rerun()

# 3. Brief
if ss.stage == "done" and ss.get("result"):
    brief = MarketBrief(**ss.result["brief"])
    st.markdown(to_markdown(brief))
    st.download_button("Download brief (JSON)", brief.model_dump_json(indent=2),
                       file_name="brief.json")
