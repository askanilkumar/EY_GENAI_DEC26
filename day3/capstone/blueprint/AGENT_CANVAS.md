# Agent canvas — fill this BEFORE you write code (20 minutes)

Use it for your capstone, and again for any agent at work. Short phrases are enough.

| # | Question | Your answer |
|---|---|---|
| 1 | **User and job**: who uses it, and which task do they do today by hand? How many times a day? | |
| 2 | **Should this even be an agent?** Are the steps always the same (→ a workflow/chain is enough) or does the next step depend on what it finds (→ agent)? | |
| 3 | **Inputs**: what does the user type / upload? Example of 3 real requests. | |
| 4 | **Data and systems** (become tools): which APIs, DBs, documents? Read-only or write? | |
| 5 | **Rules that must ALWAYS hold** (code, not prompt): limits, thresholds, policies. | |
| 6 | **What the LLM does** (only this): understand the request, call tools, explain. | |
| 7 | **Human approval**: which outputs or actions need a person, and who is that person? | |
| 8 | **Guardrails**: input (PII, injection), action (limits, allow-list), output (what must never be said). | |
| 9 | **Golden tests**: 5 must-answer, 2 must-refuse, 1 must-pause-for-approval, 1 guardrail trap. | |
| 10 | **Run it for real**: where it runs, who owns it, cost per request, how you trace it, what if the model is down. | |

Pattern to map it on:  understand → analyse (rules) → work (agent + tools) → guardrail → approval? → finalize
