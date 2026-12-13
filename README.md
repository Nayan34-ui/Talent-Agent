# Talent Market Scout Agent
Live app: https://talent-agent.streamlit.app
A human-in-the-loop agent built with LangGraph and LangChain. It takes a hiring request (for example "Data Analyst, Bangalore"), asks the user clarifying questions if needed, fetches real job postings from the Adzuna API, and writes a structured market brief (JSON and Markdown): demand, pay, in-demand skills, recommendations and a hiring outlook.

## How it works

    intake -> (ambiguous?) -> clarify [interrupt] -> guard -> plan -> fetch -> (enough relevant postings?)
                                                                              |-- no, retries left --> broaden --> fetch
                                                                              |-- yes, or retries used up --> analyse -> brief

- **State:** a typed `ScoutState` (`src/state.py`). `run_notes` uses `operator.add`, so every node can append notes.
- **Decision 1 (`route_after_intake`):** if the request is ambiguous, the graph goes to `clarify`, which calls `interrupt()` and waits. The run resumes with `Command(resume=answers)` on the same `thread_id` (checkpointer: `MemorySaver`). Clear requests skip the pause.
- **Decision 2 (`route_after_fetch`):** if fewer than 30 *relevant* postings were found and fewer than 2 retries were used, the graph goes to `broaden` (wider date window, next page) and fetches again. After 2 retries it continues with what it has, and the brief says so.
- **Guard:** if the role or location is still empty after clarification, the guard node fills it (original request text, or all of India) and records the assumption in the run notes.
- **Tool calling:** the Adzuna search is a LangChain `@tool` (`src/tools.py`) bound to the model with `bind_tools`. The model decides which title variants to search. The tool caches responses on disk and retries only temporary errors (429, 5xx, timeouts).
- **Analysis:** numbers (counts, pay median and middle 50%, top employers, share disclosing pay) are computed in plain Python (`src/analysis.py`). The LLM only extracts skills, in batches of 25 postings (`src/skills.py`). Skills are counted once per posting and spelling variants are merged.
- **Brief:** built with Pydantic models (`src/brief.py`). The LLM writes only the summary, the job title and the outlook with a reason. Every number in the insights comes from the computed analysis, never from the LLM.
- **Confidence tags:** High = 30 or more postings, Medium = 10 to 29, Low = under 10. Skill insights are capped at Medium, because Adzuna returns shortened descriptions.
- **Structured output reliability:** `structured_llm()` retries, then falls back to a second mode and a smaller model if the model returns free text.

## Setup

Python 3.10 or newer is recommended.

    python -m venv .venv
    source .venv/bin/activate        (Windows: .venv\Scripts\activate)
    pip install -r requirements.txt
    cp .env.example .env             (then fill in your keys)

You need a Groq API key and a free Adzuna App ID and App Key (developer.adzuna.com). The Adzuna key I used had a small call limit, so responses are cached in `data/cache`.

## Run

    python -c "from main import run; run('Data Analyst, Bangalore', 'my_run')"

If the agent needs more detail it asks in the terminal and resumes from your answers. Output goes to `samples/<name>/` as `brief.json`, `brief.md` and `questions.json`.

## Sample runs

- `samples/clear_run/`: "Data Analyst, Bangalore" (no pause; the search was broadened twice)
- `samples/ambiguous_run/`: "Engineer, Texas" (pauses for clarification, then resumes)

## Known limitations

- Adzuna returns shortened job descriptions, so skill counts are lower than the real figures.
- The agent sees only the most recent postings (about 50 per page), not the whole market, so recency numbers look fresher than the market really is.
- Relevance is a simple title-word match. It can miss related titles such as "Software Developer" for "Software Engineer".
- The hiring outlook uses demand and pay signals only. There is no data on how many candidates exist.
- `MemorySaver` keeps paused runs in memory only, so a paused run is lost if the process restarts.
- Batches above 200 postings and forced API failures were not tested.
- No web UI, parallel batch analysis, second approval pause or long-term memory.

See `WRITEUP.md` for the architecture, the human-in-the-loop design, failure modes and next steps.
