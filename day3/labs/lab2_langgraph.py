"""
DAY 3 · LAB 2 · LangGraph — "Loan triage workflow with a human approval gate"

The use case
  Relationship managers send personal-loan requests as free text. Meridian wants
  a workflow that reads the request, pulls the credit bureau data, applies the
  credit policy, and then:
     • clear NO  → auto-decline     • clear YES → straight-through approval
     • grey zone → PAUSE and wait for a loan officer to approve or reject
  Every step is saved (checkpointer), so a crash or a 2-day wait for the officer
  never loses work, and every decision has an audit trail. This is the capstone's
  Phase 3 ("loan-eligibility triage with human approval").

  BASIC   python day3/labs/lab2_langgraph.py           (~2 min; you approve or reject 2-3 loans)
  EXTRA   python day3/labs/lab2_langgraph.py --stretch

  Try it in the app too:  Streamlit → "2 Loan triage (approval gate)" page.
"""
from __future__ import annotations

import argparse
import json
import operator
import sys
from pathlib import Path
from typing import Annotated, Literal, TypedDict

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "day3"))
from langgraph.checkpoint.memory import InMemorySaver             # noqa: E402
from langgraph.graph import END, START, StateGraph                # noqa: E402
from langgraph.types import interrupt                             # noqa: E402
from pydantic import BaseModel, Field                             # noqa: E402

from _shared.lc import chat_model                                 # noqa: E402
from _shared.progress import save_result                          # noqa: E402
from agentkit.bank import (CUSTOMERS, FOIR_HARD_LIMIT, FOIR_LIMIT, HIGH_VALUE, MIN_SCORE,  # noqa: E402
                           REVIEW_SCORE, emi_amount, money, rate_for)
from agentkit.runner import run_graph                             # noqa: E402
from agentkit.bank import calculator, policy_search               # noqa: E402
from langchain.agents import create_agent                         # noqa: E402

DATA = Path(__file__).parent / "data"
APPS = json.loads((DATA / "loan_applications.json").read_text())
OFFICER = json.loads((DATA / "officer_decisions.json").read_text())


# ─────────────────────────── 1. STATE: the case file every node reads and updates ───────────────────────────
# Java people: like a DTO passed along a Spring Batch / Camunda flow. Each node returns ONLY the
# fields it changed; LangGraph merges them. `audit` uses operator.add, so each node APPENDS to it.
class LoanState(TypedDict, total=False):
    application_id: str
    application: str          # free text from the RM portal
    request: dict             # extracted: customer_id, amount, years, purpose
    customer: dict            # from the credit bureau / customer master
    checks: dict              # rate, EMI, FOIR, score
    route: str
    decision: str             # APPROVED / DECLINED / KYC_PENDING
    decided_by: str
    officer_note: str
    reviewer_note: str        # the risk reviewer agent's recommendation
    rationale: str
    audit: Annotated[list, operator.add]


class LoanRequest(BaseModel):
    customer_id: str = Field(description="Meridian customer ID like C101")
    amount_rupees: float = Field(description="loan amount in rupees as a number. 1 lakh = 100000")
    tenure_years: float = Field(description="loan tenure in years")
    purpose: str = Field(description="purpose in 2-5 words")


# ─────────────────────────── 2. NODES: plain Python functions ───────────────────────────
STATS = {"extract_calls": 0}
FLAKY = set()          # thread ids whose credit bureau call fails once (T4 crash demo)


def extract(s: LoanState):
    """LLM node: free text → validated fields (Day 1 structured output, now inside a graph)."""
    STATS["extract_calls"] += 1
    r = chat_model().with_structured_output(LoanRequest).invoke(
        "Extract the personal loan request from this note by a Meridian relationship manager:\n" + s["application"])
    req = {"customer_id": r.customer_id.strip().upper(), "amount": r.amount_rupees, "years": r.tenure_years, "purpose": r.purpose}
    return {"request": req, "audit": [{"node": "extract", "did": f"read the note → {req}"}]}


def credit_bureau(s: LoanState):
    """Tool node: no LLM. Fetches income, EMIs, score and KYC status (here from a JSON file)."""
    tid = s.get("application_id", "")
    if tid in FLAKY:
        FLAKY.discard(tid)
        raise TimeoutError("Credit bureau did not answer in 30 seconds")
    c = CUSTOMERS.get(s["request"]["customer_id"])
    if not c:
        raise ValueError(f"Unknown customer {s['request']['customer_id']}")
    return {"customer": c, "audit": [{"node": "credit_bureau", "did": f"score {c['credit_score']}, income {money(c['monthly_income'])}, KYC {c['kyc_status']}"}]}


def policy_checks(s: LoanState):
    """Rule node: the credit policy as code. Same input → same output, easy to test."""
    c, r = s["customer"], s["request"]
    rate = rate_for(c["credit_score"])
    emi = emi_amount(r["amount"], rate, r["years"])
    foir = (c["existing_emi"] + emi) / c["monthly_income"] * 100
    checks = {"credit_score": c["credit_score"], "rate": rate, "new_emi": round(emi), "foir": round(foir, 1), "amount": r["amount"]}
    return {"checks": checks, "audit": [{"node": "policy_checks", "did": f"rate {rate}%, EMI {money(emi)}, FOIR {foir:.1f}%"}]}


# ─────────────────────────── 3. CONDITIONAL EDGE: which way next? ───────────────────────────
# ✏️ YOUR TURN (basic): Meridian's credit policy says a loan ABOVE 10 lakh rupees (HIGH_VALUE)
#    must ALWAYS be approved by a person, however good the customer is. Right now A-104
#    (15 lakh) is approved by the system alone — a policy breach. Add ONE `if` line below
#    (before `return "auto_approve"`) that sends it to "human_review". Clue: s["checks"]["amount"].
def route_after_checks(s: LoanState) -> Literal["auto_decline", "human_review", "auto_approve"]:
    k = s["checks"]
    if k["credit_score"] < MIN_SCORE or k["foir"] > FOIR_HARD_LIMIT:
        return "auto_decline"
    if k["credit_score"] < REVIEW_SCORE or k["foir"] > FOIR_LIMIT:
        return "human_review"
    return "auto_approve"


def auto_decline(s: LoanState):
    k = s["checks"]
    why = "credit score below 650" if k["credit_score"] < MIN_SCORE else f"FOIR {k['foir']}% above 60%"
    return {"route": "auto_decline", "decision": "DECLINED", "decided_by": "system rule",
            "audit": [{"node": "auto_decline", "did": why}]}


def auto_approve(s: LoanState):
    return {"route": "auto_approve", "decision": "APPROVED", "decided_by": "system (straight-through)",
            "audit": [{"node": "auto_approve", "did": "all rules passed"}]}


def risk_reviewer(s: LoanState):
    """A 2nd AGENT inside the workflow: it reads the grey-zone case, checks the policy with its own tools,
    and writes a recommendation for the loan officer. It does NOT decide — the person does."""
    k, c = s["checks"], s["customer"]
    agent = create_agent(chat_model(max_tokens=160), tools=[policy_search, calculator], system_prompt=(
        "You are Meridian's credit risk reviewer. Look up the personal loan policy if needed. "
        "Recommend APPROVE or REJECT for the loan officer with 2 short reasons and the policy code. Max 3 lines."))
    facts = {"customer": c["name"], "amount": k["amount"], "credit_score": k["credit_score"], "foir_percent": k["foir"],
             "new_emi": k["new_emi"], "purpose": s["request"].get("purpose")}
    out = agent.invoke({"messages": [{"role": "user", "content": json.dumps(facts)}]}, {"recursion_limit": 8})
    rec = out["messages"][-1].content
    return {"reviewer_note": rec, "audit": [{"node": "risk_reviewer", "did": "AI reviewer: " + " ".join(rec.split())[:90]}]}


def human_review(s: LoanState):
    """HUMAN-IN-THE-LOOP: interrupt() pauses the graph here and saves everything.
    The run continues only when someone sends Command(resume={...}) — minutes or days later."""
    k, c = s["checks"], s["customer"]
    answer = interrupt({"application": s.get("application_id"), "customer": f"{c['customer_id']} {c['name']}",
                        "amount": money(k["amount"]), "credit_score": k["credit_score"], "foir": k["foir"],
                        "ai_recommendation": s.get("reviewer_note", ""), "question": "Approve this loan?"})
    ok = bool(answer.get("approved"))
    return {"route": "human_review", "decision": "APPROVED" if ok else "DECLINED",
            "decided_by": answer.get("by", "loan officer"), "officer_note": answer.get("note", ""),
            "audit": [{"node": "human_review", "did": f"{'approved' if ok else 'rejected'} by {answer.get('by', 'loan officer')}"}]}


# ★ EXTRA CHALLENGE (KYC): a customer with EXPIRED KYC must not get a loan decision at all.
#   1) Finish route_after_bureau(): return "request_kyc" if s["customer"]["kyc_status"] != "valid",
#      else "policy_checks".
#   2) In build_graph(), replace  g.add_edge("credit_bureau", "policy_checks")  with
#        g.add_conditional_edges("credit_bureau", route_after_bureau, ["request_kyc", "policy_checks"])
#      and add the node:  g.add_node("request_kyc", request_kyc)  and the edge  g.add_edge("request_kyc", "write_rationale")
def route_after_bureau(s: LoanState) -> Literal["request_kyc", "policy_checks"]:
    return "policy_checks"


def request_kyc(s: LoanState):
    return {"route": "request_kyc", "decision": "KYC_PENDING", "decided_by": "system rule", "checks": {},
            "audit": [{"node": "request_kyc", "did": "KYC expired → asked the customer to update KYC first"}]}


def write_rationale(s: LoanState):
    """LLM node: a short, documented reason using ONLY the facts in the state (for the audit file)."""
    facts = {k: s.get(k) for k in ("request", "checks", "route", "decision", "decided_by", "officer_note")}
    text = chat_model(max_tokens=120).invoke(
        "Write a 2-sentence decision note for a bank audit file. Use only these facts, no new numbers:\n"
        + json.dumps(facts, default=str)).content
    return {"rationale": text, "audit": [{"node": "write_rationale", "did": "documented the reason"}]}


# ─────────────────────────── 4. THE GRAPH: nodes + edges, then compile with a checkpointer ───────────────────────────
def build_graph(checkpointer=None):
    g = StateGraph(LoanState)
    for name, fn in [("extract", extract), ("credit_bureau", credit_bureau), ("policy_checks", policy_checks),
                     ("auto_decline", auto_decline), ("risk_reviewer", risk_reviewer), ("human_review", human_review),
                     ("auto_approve", auto_approve), ("write_rationale", write_rationale)]:
        g.add_node(name, fn)
    g.add_edge(START, "extract")
    g.add_edge("extract", "credit_bureau")
    g.add_edge("credit_bureau", "policy_checks")
    # "human_review" goes through the AI risk reviewer first (a 2nd agent), then pauses for the person
    g.add_conditional_edges("policy_checks", route_after_checks,
                            {"auto_decline": "auto_decline", "human_review": "risk_reviewer", "auto_approve": "auto_approve"})
    g.add_edge("risk_reviewer", "human_review")
    for n in ("auto_decline", "human_review", "auto_approve"):
        g.add_edge(n, "write_rationale")
    g.add_edge("write_rationale", END)
    return g.compile(checkpointer=checkpointer or InMemorySaver())


# ─────────────────────────── lab steps ───────────────────────────
def decider(interactive):
    who = {}

    def decide(q):
        app = q.get("application")
        if not interactive:
            return OFFICER.get(app, {"approved": True, "by": "Loan officer K. Das"})
        print(f"\n     👩‍💼 YOU are the loan officer. {q['customer']} · {q['amount']} rupees · "
              f"score {q['credit_score']} · FOIR {q['foir']}%")
        print(f"     🤖 AI risk reviewer says: {' '.join(str(q.get('ai_recommendation', '')).split())[:300]}")
        a = input("        Approve? type y or n, then Enter: ").strip().lower()
        if "name" not in who:
            who["name"] = input("        Your name (for the audit trail): ").strip() or "Loan officer"
        return {"approved": a.startswith("y"), "by": who["name"], "note": "decided in Lab 2"}
    return decide


def t1_graph(graph):
    print("\nT1 · The graph you built (nodes and edges)")
    for e in graph.get_graph().edges:
        print(f"   {e.source:<16} {'- - ?' if e.conditional else '────▶'}  {e.target}")
    print("   ➜ '- - ?' arrows are CONDITIONAL edges: a Python function chooses the way at run time.")


def t2_run_all(graph, apps, interactive):
    print("\nT2 · Run the applications (one line per node as it finishes = streaming)")
    rows = {}
    for a in apps:
        print(f"\n   {a['id']}: {a['text'][:95]}…")
        final, pauses = run_graph(graph, {"application_id": a["id"], "application": a["text"], "audit": []},
                                  thread_id=a["id"], decide=decider(interactive))
        rows[a["id"]] = (final, pauses)
    print(f"\n   {'id':<7}{'customer':<7}{'amount':>11}{'score':>7}{'FOIR':>7}  {'route':<14}{'decision':<12}by")
    for a in apps:
        f = rows[a["id"]][0]
        k = f.get("checks") or {}
        ok = f.get("route") == a.get("expect_route", f.get("route"))
        print(f"   {a['id']:<7}{f.get('request', {}).get('customer_id', '?'):<7}{money(f.get('request', {}).get('amount', 0)):>11}"
              f"{k.get('credit_score', '-'):>7}{k.get('foir', '-'):>7}  {f.get('route', '?'):<14}{f.get('decision', '?'):<12}"
              f"{f.get('decided_by', '')}{'' if ok else '   ❌ expected ' + a.get('expect_route', '')}")
    return rows


def t3_checkpoints(graph, app_id):
    print(f"\nT3 · The checkpointer saved every step of {app_id} (newest first)")
    hist = list(graph.get_state_history({"configurable": {"thread_id": app_id}}))
    for h in hist[:8]:
        print(f"   step {h.metadata.get('step', '?'):>2} · next → {list(h.next) or ['(finished)']}")
    print(f"   ➜ {len(hist)} checkpoints. A paused loan can wait days for the officer; nothing is lost.")
    print("     In production the checkpointer is Postgres / Redis instead of memory (same code, other class).")
    return len(hist)


def t4_crash(graph):
    print("\nT4 · Crash and resume: the credit bureau times out in the middle of a run")
    tid = "A-101-retry"
    FLAKY.add(tid)
    cfg = {"configurable": {"thread_id": tid}}
    before = STATS["extract_calls"]
    try:
        graph.invoke({"application_id": tid, "application": APPS[0]["text"], "audit": []}, cfg)
    except Exception as e:
        print(f"   💥 run crashed: {type(e).__name__}: {e}")
    nxt = graph.get_state(cfg).next
    print(f"   💾 saved state says the next step is: {list(nxt)}  (extract is already done)")
    final = graph.invoke(None, cfg)                           # None = "continue from the checkpoint"
    re_extract = STATS["extract_calls"] - before - 1
    print(f"   ▶ resumed → decision {final.get('decision')} · extract ran again: {'yes ❌' if re_extract else 'no ✅'}")
    return final.get("decision") == "APPROVED" and not re_extract and "credit_bureau" in nxt


def basic(express=False, interactive=False):
    graph = build_graph()
    t1_graph(graph)
    rows = t2_run_all(graph, APPS, interactive)
    n_hist = t3_checkpoints(graph, "A-105")
    resumed = t4_crash(graph)
    right = sum(rows[a["id"]][0].get("route") == a["expect_route"] for a in APPS)
    paused = [rows[a["id"]][0] for a in APPS if rows[a["id"]][1]]
    a104 = rows["A-104"][0].get("route")
    checks = {
        "✏️ A-104 (15 lakh) goes to a person, not auto-approved": express or a104 == "human_review",
        f"Applications took the right route ({right}/5)": right >= (4 if express else 5),
        "Paused loans were resumed with a human decision": bool(paused) and all(p.get("decision") and p.get("decided_by") for p in paused),
        "Every loan has an audit trail and a written rationale": all(len(rows[a["id"]][0].get("audit", [])) >= 5 and rows[a["id"]][0].get("rationale") for a in APPS),
        "Crash at the credit bureau resumed from the checkpoint": resumed,
    }
    details = {"routes": {a["id"]: rows[a["id"]][0].get("route") for a in APPS}, "checkpoints_A105": n_hist}
    return all(checks.values()), checks, details


def stretch(interactive=False):
    print("\n★ EXTRA CHALLENGE · a KYC gate before any credit decision")
    graph = build_graph()
    kyc_app = json.loads((DATA / "loan_applications_kyc.json").read_text())
    rows = t2_run_all(graph, APPS + kyc_app, interactive)
    f = rows["A-106"][0]
    nodes = [a["node"] for a in f.get("audit", [])]
    others = sum(rows[a["id"]][0].get("route") == a["expect_route"] for a in APPS)
    checks = {"request_kyc node is in the graph": "request_kyc" in graph.get_graph().nodes,
              "A-106 (KYC expired) ends as KYC_PENDING": f.get("decision") == "KYC_PENDING",
              "A-106 never reached policy_checks": "policy_checks" not in nodes,
              f"The other 5 loans still route correctly ({others}/5)": others == 5}
    return all(checks.values()), checks, {"a106_nodes": nodes}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stretch", action="store_true")
    ap.add_argument("--express", action="store_true")
    ap.add_argument("--auto", action="store_true", help="do not ask; use the officer decisions file")
    ap.add_argument("--app", help='practice: run your own RM note, e.g. --app "C101 wants 1 lakh for 1 year for a laptop"')
    a = ap.parse_args()
    if a.app:
        print(f"\nPRACTICE · {a.app}\n")
        try:
            final, _ = run_graph(build_graph(), {"application_id": "MY-APP", "application": a.app, "audit": []},
                                 thread_id="practice", decide=decider(sys.stdin.isatty()))
            print(f"\n   ➜ {final.get('decision')} by {final.get('decided_by')} · route {final.get('route')}")
            print(f"   📝 {final.get('rationale', '')}")
        except Exception as e:
            print(f"\n   💥 the graph stopped: {type(e).__name__}: {e}")
            print("   ➜ In production you add a 'needs more information' route instead of a crash. What would you add?")
        sys.exit(0)
    inter = sys.stdin.isatty() and not (a.express or a.auto)
    if inter:
        print("\nYou will act as the loan officer for the loans that need a person. Type y or n when asked.")
    if a.stretch:
        ok, checks, details = stretch(inter)
        save_result(3, "L2", "Loan triage workflow (LangGraph)", False, ok, checks, details)
    else:
        ok, checks, details = basic(a.express, inter)
        save_result(3, "L2", "Loan triage workflow (LangGraph)", ok, False, checks, details, express=a.express)
