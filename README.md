# Talent Market Scout Agent

A human-in-the-loop agent built with LangGraph and LangChain. It takes a hiring request
(for example "Data Analyst, Bangalore"), asks the user clarifying questions if needed,
fetches real job postings from the Adzuna API, and writes a structured market brief
(JSON and Markdown): demand, pay, in-demand skills, recommendations and a hiring outlook.

## How it works
