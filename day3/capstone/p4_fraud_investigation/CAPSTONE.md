# Capstone #4 Fraud Detection & Investigation Assistant

Name: ____________ · Lab VM: hgenai__ · Date: 13 Dec 2026

> ✏️ How to fill this: write short, plain sentences under each heading (25+ words per section).
> The lines starting with > are hints — they do not count. EY scores this document with the evaluation sheet.
> Tip: run `python day3/labs/lab7_capstone.py` first — it writes graph.mmd and eval_report.md that you can paste here.

## 1. Problem and user
> ✏️ (Problem relevance, 15%) Who is the user (a fraud analyst in fraud operations)? What do they do by hand today
> (read each alert, score the risk, decide clear/block/SAR), how often, and why does it matter (money lost, customer
> trust, regulator)? One line on what is OUT of scope.

## 2. Architecture
> ✏️ (Architecture, 20%) Paste the Mermaid diagram from graph.mmd between ```mermaid fences, then explain the flow in
> 4-6 lines: understand → analyse (rules score) → work (agent + tools) → guardrail → investigator approval → finalize.

## 3. Integration points and design decisions
> ✏️ (Architecture, 20%) The data sources behind each tool and what they would be in production (transaction stream,
> device-fingerprint service, case-management system, sanctions list). Explain 2-3 decisions: why the risk score is
> rules in code (explainable, testable) not the LLM, why the agent links alerts, why the investigator approval step.

## 4. How to run
> ✏️ (Technical implementation, 20%) Exact commands for the checker and the UI, the Python packages, the .env keys
> needed (names only, never the values), and the folder structure.

## 5. Agentic depth
> ✏️ (Agentic depth, 15%) Tools and what each does, multi-step reasoning (score → link related alerts → write SAR),
> the audit trail, memory (thread / checkpointer) and the human-in-the-loop interrupt. This kit: explainable points
> model, link analysis, SAR summary, card-number + no-accusation guardrail, investigator approval.

## 6. Enterprise readiness
> ✏️ (Enterprise readiness, 10%) Where it runs (Azure, on-prem), how it connects to the transaction stream and case
> system, how it scales (stateless API + Postgres checkpointer, a queue for approvals), cost per request (from
> eval_report.md), latency, what happens if the model is down.

## 7. Governance and evaluation
> ✏️ (Governance 10% + output quality 5%) Guardrails (input injection, output: no full card number, no accusation),
> who approves what, the audit trail, data privacy (PII masking, last 4 of card only, no real customer data). Paste
> the golden-test table from eval_report.md and say what failed and why.

## 8. Limitations and next steps
> ✏️ (Documentation 5%) Be honest: 3 limitations you saw (e.g. rules are simple, no real device graph, English only),
> and 3 next steps to take this to production.
