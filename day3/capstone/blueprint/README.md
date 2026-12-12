# Blueprint — start any enterprise agent from here

A complete, working agent on a neutral example (incident triage for an on-call team), built on the same
7-node pattern as the capstone kits. Use it to start an agent at work.

1. Fill **AGENT_CANVAS.md** (20 min). If question 2 says "steps are always the same", build a workflow, not an agent.
2. Copy this folder, then replace the 6 `REPLACE` blocks in `agent.py`. Copilot prompts: `../PROMPTS.md` → "Blueprint".
3. Write `tests.json` first (golden tests), then code until they pass: `python day3/labs/lab7_capstone.py --kit <folder>`.
4. Try it in the UI: `streamlit run day3/capstone/ui.py --server.port 8502`.

At work, swap: JSON files → your APIs/DB · `InMemorySaver` → `PostgresSaver` · our `Tracer` → LangSmith / Langfuse ·
simple regex guards → Azure AI Content Safety / Presidio. The pattern stays the same.
