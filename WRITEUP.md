# Talent Market Scout: write-up

## Architecture
The agent is a LangGraph `StateGraph` over a typed `ScoutState` (`TypedDict`). Fields: `raw_request` (never overwritten), `role`, `location`, `details`, `needs_clarification`, `questions`, `answers`, `search_plan`, `postings`, `retry_count`, `analysis`, `brief` and `run_notes`. `run_notes` uses `operator.add`, so each node appends and nothing is overwritten. Nodes: intake, clarify, guard, plan, fetch, broaden, analyse, brief.

Routing is done in the graph, not by the LLM. `route_after_intake` decides clarify or skip. `route_after_fetch` counts *relevant* postings (title match, not just fetched ones) and sends the run to `broaden` if there are fewer than 30 and fewer than 2 retries were used. A separate guard node fills an empty role or location from the original request and records the assumption.

I split the work on purpose. All numbers (counts, median pay, middle 50%, pay disclosure share, top employers) are computed in plain Python. The LLM only extracts skills from posting text, and writes the summary, job title and outlook reason. The brief's insights are built in code from the computed numbers, so the model cannot invent a figure.

## Human-in-the-loop
`clarify_node` calls `interrupt()` as its first statement and the graph stops, returning the questions. A `MemorySaver` checkpointer stores the state under a `thread_id`. The caller resumes with `Command(resume=answers)` on the same thread. On resume the node re-runs from the top and `interrupt()` returns the answers, so nothing expensive is placed before it. The answers are merged with the original request by the LLM to produce the final role and location.

## Failure modes (what it gets wrong)
- **Skill counts are too low.** Adzuna returns shortened descriptions (about 500 characters), so skills mentioned later in the text are never seen. Skill insights are capped at Medium confidence for this reason.
- **Recency is flattering.** I fetch the newest postings first and see about 50 per page, not the whole market, so "posted in the last 7 days" looks higher than the market really is.
- **Relevance is crude.** A posting counts only if all words of a title variant appear in its title. This misses related titles ("Software Developer" for "Software Engineer") and can keep unrelated ones that share the words.
- **The outlook has no supply data.** Hard to fill, Competitive or Favourable is judged from demand and pay signals only. The prompt says so, but the rating is still a judgement. When no relevant postings exist it returns a placeholder "Competitive" and says so.
- **Pay normalisation is a heuristic.** A value under 500 is treated as hourly and multiplied by 2080 hours. Adzuna-predicted pay is excluded. Currency is assumed from the country code. Duplicate removal uses (title, company, location), which can merge genuinely different openings.
- **The model is not fully reliable.** The reasoning model sometimes answered a structured-output request in free text (a `tool_use_failed` error). I added a retry and fallbacks (another mode, then a smaller model). Intake can also judge ambiguity inconsistently between runs.
- **Not tested:** batches above 200 postings (largest run was 140 fetched), forced rate-limit and timeout failures (the retry code exists but I did not simulate them), and the web UI, which I did not build. `MemorySaver` keeps paused runs only in memory.
- **No formal evaluation.** I checked outputs by hand against the fetched postings. I have no accuracy figure.

## What's next
1. Fetch the full posting text from the posting URL so skills and pay are read from complete descriptions.
2. Replace the title-word match with an LLM or embedding relevance check, and evaluate it on a small hand-labelled set.
3. Add the second pause so the user approves the search plan, a small web UI for the pause, and parallel batch analysis with the `Send` API.
4. Use a persistent checkpointer, and a LangGraph Store to remember preferences such as currency.
5. Pull in a second jobs source, so one API's coverage and call limits do not decide the result.
