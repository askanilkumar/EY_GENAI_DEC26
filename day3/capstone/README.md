# Capstone — build your banking agent (Level 7 · Sunday 13 Dec · VMs on until night)

You picked a problem statement. Each kit below is a **working starter**: data, tools, a LangGraph with an
approval gate, a guardrail, an audit trail, golden tests and a document template. You finish it, prove it with
tests, and present it.

| Kit | Problem statement | Folder |
|---|---|---|
| p2 | #2 Conversational Financial Statement Analyzer — **3 agents**: supervisor + numbers analyst + notes reader (+ writer) | `p2_fin_statements/` |
| p1 | #1 Intelligent Invoice & Expense Reconciliation Agent | `p1_invoice_recon/` |
| p3 | #3 AI Credit Risk & Loan Underwriting Assistant | `p3_credit_risk/` |
| p4 | #4 Fraud Detection & Investigation Assistant — alert scoring, link analysis, SAR summary | `p4_fraud_investigation/` |
| p9 | #9 Payments Exception, Dispute & Chargeback Resolution Agent | `p9_payment_disputes/` |
| own | Another problem? Copy `blueprint/` (fill `AGENT_CANVAS.md` first) | `my_project/` |

## The plan (about 2 hours 15 min, then presentations)

Try any kit first with one question: `python day3/capstone/try.py "What is Kaveri's current ratio in FY26?"` (add `--kit p1` etc. for the others). p1, p3 and p9 use one agent; if you want the multi-agent feel there, split the `work` node into 2 specialists like p2 (Copilot prompt: “Using p2_fin_statements/agent.py as the pattern, split the work node into …”).


| Time | Step | What you do |
|---|---|---|
| 10 min | **1. Understand** | Open `<kit>/agent.py`. Read the top comment. Ask Copilot the "Understand the kit" prompt (PROMPTS.md). |
| 5 min | **2. First run** | `python day3/labs/lab7_capstone.py` — it asks which kit (p1, p2, p3, p9) and remembers it. Some tests fail — that is expected. |
| 50 min | **3. TODO 1, 2, 3** | One TODO at a time: prompt Copilot (PROMPTS.md → your kit), apply, then run just that test, e.g. `--only T3`. |
| 10 min | **4. Try the UI** | `streamlit run day3/capstone/ui.py --server.port 8502` → http://localhost:8502. Approve / reject in the browser. |
| 25 min | **5. Document** | Fill `<kit>/CAPSTONE.md` (8 sections = EY's scoring sheet). Paste `graph.mmd` and `eval_report.md`. |
| 15 min | **6. Extra** | BONUS feature, more tests, then `--stretch`. |
| 15 min each | **7. Present** | Live demo + architecture + results + limitations (see below). |

## What EY scores (and where it is in your kit)

| EY criterion | Weight | Your evidence |
|---|---|---|
| Problem relevance | 15% | CAPSTONE.md §1 |
| Architecture (agent flow, integration, design decisions) | 20% | `graph.mmd` + CAPSTONE.md §2–3 |
| Technical implementation (working code, structure, frameworks) | 20% | `agent.py` + passing tests + §4 |
| Agentic depth (RAG / memory / tools, multi-step) | 15% | tools, rules node, approval interrupt + §5 |
| Enterprise readiness (deployment, integration, scale) | 10% | §6 |
| Governance (documentation + code) | 10% | guardrails, approvals, audit + §7 |
| Output quality (relevance, UX) | 5% | the UI demo |
| Documentation | 5% | the whole CAPSTONE.md |

## The checker (your Level 5 code)

```bash
python day3/labs/lab7_capstone.py                # first time: asks your kit (or --kit p2), then remembers it
python day3/labs/lab7_capstone.py --only T3      # one test, fast, while you work
python day3/labs/lab7_capstone.py                # full run (2–3 min) → basic code
python day3/labs/lab7_capstone.py --stretch      # all tests + bonus + full CAPSTONE.md → extra code
```
Basic code: 80% of golden tests, the approval gate works, the guardrail test passes, refusals work, and 4 of 8
CAPSTONE.md sections are written. Each run writes `graph.mmd` (diagram) and `eval_report.md` (results table).

## 15-minute presentation (2–3 people present, picked with the wheel)

1. **Problem and user** (1 min) — who, what they do today, why it matters.
2. **Architecture** (3 min) — the graph: which parts are rules, which part is the LLM, where a person approves.
3. **Live demo** (5 min) — in the UI: one normal request, one that pauses for approval (approve it), one it must refuse.
4. **Evaluation** (2 min) — the eval_report table: what passed, what failed and why.
5. **Governance and limitations** (2 min) — guardrails, audit trail, 2 honest limitations, next steps.
6. **Q&A / peer review** (2 min).

🔒 Sample data only. Never put client or customer data, or keys, into the kit, Copilot or chat.
