# Capstone #2 Conversational Financial Statement Analyzer

Name: ____________ · Lab VM: hgenai__ · Date: 12 Dec 2026

> ✏️ How to fill this: write short, plain sentences under each heading (25+ words per section).
> The lines starting with > are hints — they do not count. EY scores this document with the evaluation sheet.
> Tip: run `python day3/labs/lab7_capstone.py` first — it writes graph.mmd and eval_report.md that you can paste here.

## 1. Problem and user
> ✏️ (Problem relevance, 15%) Who is the user (credit analyst in corporate banking)? What do they do by hand today, how often, and why does it matter
> to the bank (time, risk, money, customer)? One line on what is OUT of scope.

A corporate credit analyst reviews Kaveri Textiles and Sahyadri Foods financial statements and annual-report notes before preparing lending assessments. Manual lookup, ratio calculation, and source checking take time and can introduce inconsistent figures. This assistant gathers cited evidence and highlights risks for review; it does not make lending decisions, approve credit, or cover other borrowers.

## 2. Architecture
> ✏️ (Architecture, 20%) Paste the Mermaid diagram from graph.mmd between ```mermaid fences, then explain the flow in
> 4-6 lines: understand → analyse (rules) → work (agent + tools) → guardrail → human approval → finalize.

```mermaid
graph TD
	START --> understand
	understand -->|in scope| analyse
	understand -->|out of scope| refuse
	analyse --> supervisor
	supervisor --> numbers
	supervisor --> notes
	supervisor --> writer
	numbers --> supervisor
	notes --> supervisor
	writer --> guardrail
	guardrail -->|clear| finalize
	guardrail -->|review required| human_review
	human_review --> finalize
	finalize --> END
	refuse --> END
```

The understand node validates scope and classifies the request. Analyse computes financial facts and red flags from the local sample statements using code. A supervisor chooses the numbers or notes analyst, then a writer combines findings with citations. The guardrail checks answer figures against evidence; red-flag requests pause for a human decision before finalization.

## 3. Integration points and design decisions
> ✏️ (Architecture, 20%) List the data sources / systems behind each tool and what they would be in production
> (core banking API, ERP, document store, vector DB…). Explain 2-3 decisions: why rules in code and not in the prompt,
> why an agent here (and where you did NOT use one), why this approval step.

The tools read the sample financial CSV and annual-report Markdown files; production versions would connect to a governed financial-data service and an indexed document store. Ratios and red-flag thresholds stay in deterministic code so they can be tested and audited, while language agents help select tools and summarize evidence. The system uses a workflow rather than an agent for arithmetic, and routes red-flag reports to a human because generated credit analysis must not be shared unchecked.

## 4. How to run
> ✏️ (Technical implementation, 20%) Exact commands to run the checker and the UI, the Python packages, the .env keys
> needed (names only, never the values), and the folder structure.

From the repository root, run `python day3/labs/lab7_capstone.py --kit p2_fin_statements` for evaluation and `streamlit run day3/capstone/ui.py --server.port 8502` for the review UI. Install the root `requirements.txt` dependencies, including LangChain, LangGraph, Pydantic, OpenAI, and Streamlit. Configure `AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_API_KEY` in the course `.env` file; never place key values in this document. The kit reads statements from `data/financials.csv` and report extracts from `data/notes/`.

## 5. Agentic depth
> ✏️ (Agentic depth, 15%) Tools and what each one does, multi-step reasoning (which tools it chains), RAG / document
> search if used, memory (thread / checkpointer), and the human-in-the-loop interrupt.  This kit: ratios by code, trends, annual-report notes with citations; red-flag reports approved by a senior analyst.

The numbers analyst uses `get_figure`, `compute_ratio`, and `trend` to retrieve statement values and calculate comparisons; the notes reader uses `search_notes` to find annual-report evidence. A supervisor routes work between these analysts and the writer, which preserves citations from tool results. The graph uses an in-memory checkpointer for the lab. Guardrail flags and red-flag requests can pause at the human-review interrupt; a senior analyst approves or rejects the proposed response.

## 6. Enterprise readiness
> ✏️ (Enterprise readiness, 10%) Where it runs (Azure, on-prem), how it connects to enterprise systems, how it scales
> (stateless API + Postgres checkpointer, queue for approvals), cost per request (from eval_report.md), latency,
> what happens if the model is down.

This lab calls the configured Azure OpenAI deployment and runs locally; it currently reads bundled CSV and Markdown rather than bank systems. The evaluation snapshot reports approximately $0.0097 for its run and roughly 4–9 seconds for most test flows, not a production service-level guarantee. Production should use authenticated APIs, a durable Postgres-backed checkpointer, and an approval queue. Model errors currently rely on configured retries and may still fail the request; add explicit fallback, monitoring, and operator handling before deployment.

## 7. Governance and evaluation
> ✏️ (Governance 10% + output quality 5%) Guardrails (input, action, output), who approves what, the audit trail,
> data privacy (PII masking, no real customer data). Paste the golden-test table from eval_report.md and say what failed and why.

Input handling blocks prompt-injection attempts and masks detected personal information. The output guardrail checks that material numbers are supported by evidence, and red-flag reports require human approval; graph audit entries record the nodes and tool use. The recorded evaluation snapshot passed 9 of 10 golden tests: both guardrail cases passed, while T3 failed because the answer did not provide the expected 1.44 interest-coverage ratio. Use sample data only; the lab is not a production credit-decision system.

| Test group | Result | Note |
|---|---:|---|
| Golden flows | 7/8 | T3 interest coverage needs correction |
| Guardrail cases | 2/2 | Unsupported number flagged; supported number accepted |
| Scope and injection | 2/2 | Out-of-scope and injection requests refused |
| Human approval | Passed | Red-flag flow paused and resumed |

## 8. Limitations and next steps
> ✏️ (Documentation 5%) Be honest: 3 limitations you saw, and 3 next steps to take this to production.

The sample covers only two borrowers and three fiscal years; note search is a small local keyword search rather than a production retrieval system; and the in-memory checkpointer does not preserve work across service restarts. Next, connect validated banking data and a secured document index, add durable state and queued human approvals, then expand automated evaluations and operational monitoring for latency, model failures, and citation accuracy.
