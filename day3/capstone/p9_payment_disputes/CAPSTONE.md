# Capstone #9 Payments Exception, Dispute & Chargeback Resolution Agent

Name: ____________ · Lab VM: hgenai__ · Date: 12 Dec 2026

> ✏️ How to fill this: write short, plain sentences under each heading (25+ words per section).
> The lines starting with > are hints — they do not count. EY scores this document with the evaluation sheet.
> Tip: run `python day3/labs/lab7_capstone.py` first — it writes graph.mmd and eval_report.md that you can paste here.

## 1. Problem and user
> ✏️ (Problem relevance, 15%) Who is the user (Payments Operations analyst)? What do they do by hand today, how often, and why does it matter
> to the bank (time, risk, money, customer)? One line on what is OUT of scope.

## 2. Architecture
> ✏️ (Architecture, 20%) Paste the Mermaid diagram from graph.mmd between ```mermaid fences, then explain the flow in
> 4-6 lines: understand → analyse (rules) → work (agent + tools) → guardrail → human approval → finalize.

## 3. Integration points and design decisions
> ✏️ (Architecture, 20%) List the data sources / systems behind each tool and what they would be in production
> (core banking API, ERP, document store, vector DB…). Explain 2-3 decisions: why rules in code and not in the prompt,
> why an agent here (and where you did NOT use one), why this approval step.

## 4. How to run
> ✏️ (Technical implementation, 20%) Exact commands to run the checker and the UI, the Python packages, the .env keys
> needed (names only, never the values), and the folder structure.

## 5. Agentic depth
> ✏️ (Agentic depth, 15%) Tools and what each one does, multi-step reasoning (which tools it chains), RAG / document
> search if used, memory (thread / checkpointer), and the human-in-the-loop interrupt.  This kit: rules-based classification, SLA clock and compensation, policy-grounded resolution, senior ops approval.

## 6. Enterprise readiness
> ✏️ (Enterprise readiness, 10%) Where it runs (Azure, on-prem), how it connects to enterprise systems, how it scales
> (stateless API + Postgres checkpointer, queue for approvals), cost per request (from eval_report.md), latency,
> what happens if the model is down.

## 7. Governance and evaluation
> ✏️ (Governance 10% + output quality 5%) Guardrails (input, action, output), who approves what, the audit trail,
> data privacy (PII masking, no real customer data). Paste the golden-test table from eval_report.md and say what failed and why.

## 8. Limitations and next steps
> ✏️ (Documentation 5%) Be honest: 3 limitations you saw, and 3 next steps to take this to production.
