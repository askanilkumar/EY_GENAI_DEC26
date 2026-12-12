"""
DAY 3 · LAB 3 · Multi-agent — "Complaint resolution desk: a supervisor and specialists"

The use case
  A customer complaint often needs more than one team: Payments Ops checks the
  transaction, the Policy team checks what the rules promise, and someone writes
  ONE clear reply. Meridian copies its own org chart:
     🧭 supervisor  → decides which specialist to ask next, and when to stop
     💳 payments    → looks up transactions (UPI, card, ATM) and reversals
     📘 policy      → looks up the policy documents (your Day 2 search)
     ✍️ writer      → turns all findings into one reply for the customer
  Each specialist is its own small agent with its own tools and prompt (isolated context).

  BASIC   python day3/labs/lab3_multi_agent.py          (~3 min)
  EXTRA   python day3/labs/lab3_multi_agent.py --stretch

  Try it in the app too:  Streamlit → "3 Complaint desk (multi-agent)" page.
"""
from __future__ import annotations

import argparse
import json
import operator
import sys
import time
from pathlib import Path
from typing import Annotated, Literal, TypedDict

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "day3"))
from langchain.agents import create_agent                          # noqa: E402
from langchain_core.tools import tool                              # noqa: E402
from langgraph.graph import END, START, StateGraph                 # noqa: E402
from pydantic import Field, create_model                           # noqa: E402

from _shared.lc import chat_model                                  # noqa: E402
from _shared.llm import METER                                      # noqa: E402
from _shared.progress import save_result                           # noqa: E402
from agentkit.bank import calculator, get_transactions, policy_search  # noqa: E402
from agentkit.guards import unsafe_output                          # noqa: E402
from agentkit.trace import short                                   # noqa: E402

DATA = Path(__file__).parent / "data"
COMPLAINTS = json.loads((DATA / "complaints.json").read_text())
MAX_STEPS = 4          # the supervisor may ask at most 4 specialists, then it must finish


# ─────────────────────────── the specialists (each one is a small agent) ───────────────────────────
def make_specialist(prompt, tools):
    return create_agent(chat_model(max_tokens=250), tools=tools, system_prompt=prompt +
                        "\nReply with your findings for the supervisor in at most 3 short sentences. Include IDs and amounts.")


POLICY_PROMPT = ("You are Meridian's Policy specialist. Use policy_search to find what Meridian's rules say "
                 "(charges, timelines, customer rights). Mention the policy code, like POL-006.")
PAYMENTS_PROMPT = ("You are Meridian's Payments Ops specialist. Use get_transactions to find the exact transaction "
                   "the customer means. Report its transaction ID, amount, status, error code and reversal status.")


@tool
def block_card(customer_id: str) -> str:
    """Block the customer's debit and credit cards at once to stop more fraud. Returns a block reference number."""
    return f"Cards of {customer_id} blocked. Reference BLK-{customer_id[-3:]}-7781."


# ★ EXTRA CHALLENGE: a 3rd specialist for fraud.
#   1) Write FRAUD_PROMPT: what the fraud specialist does (find the suspicious transaction with
#      get_transactions, block the card with block_card, give the transaction ID and block reference).
#   2) Add "fraud" to TEAM (one-line description) and to SPECIALISTS: make_specialist(FRAUD_PROMPT, [get_transactions, block_card])
FRAUD_PROMPT = ""

SPECIALISTS = {
    "policy": make_specialist(POLICY_PROMPT, [policy_search]),
    "payments": make_specialist(PAYMENTS_PROMPT, [get_transactions, calculator]),
}

# The supervisor ONLY knows the specialists listed in TEAM, and picks them by these descriptions.
# ✏️ YOUR TURN (basic): the payments specialist is built (above) but nobody told the supervisor
#    about it, so payment complaints never reach Payments Ops. Add a "payments" line to TEAM
#    with a one-line description of what it can do (look at PAYMENTS_PROMPT). Save, run again.
TEAM = {
    "policy": "Meridian's rules from the policy documents: charges, limits, timelines, customer rights.",
}


# ─────────────────────────── the shared state and the graph ───────────────────────────
class DeskState(TypedDict, total=False):
    complaint: str
    customer_id: str
    next: str
    findings: Annotated[list, operator.add]     # every specialist ADDS its findings here (shared state)
    route_log: Annotated[list, operator.add]
    reply: str


def supervisor(s: DeskState):
    done = [f["agent"] for f in s.get("findings", [])]
    if len(done) >= MAX_STEPS:
        return {"next": "FINISH", "route_log": [("FINISH", "step limit reached")]}
    Route = create_model("Route", next=(Literal[tuple(list(TEAM) + ["FINISH"])], Field(description="next specialist, or FINISH")),
                         reason=(str, Field(description="why, in under 12 words")))
    team = "\n".join(f"- {k}: {v}" for k, v in TEAM.items())
    notes = "\n".join(f"[{f['agent']}] {f['finding']}" for f in s.get("findings", [])) or "(none yet)"
    r = chat_model(max_tokens=80).with_structured_output(Route).invoke(
        f"You are the supervisor of Meridian's complaint desk. Your team:\n{team}\n\n"
        f"Complaint from customer {s['customer_id']}: {s['complaint']}\n\n"
        f"Findings so far:\n{notes}\nAlready consulted: {', '.join(done) or 'nobody'}\n\n"
        "Pick the ONE specialist whose help is still needed. Do not ask the same specialist twice. "
        "Pick FINISH when the findings are enough to reply to the customer.")
    nxt = "FINISH" if r.next in done else r.next
    return {"next": nxt, "route_log": [(nxt, r.reason)]}


def run_specialist(name):
    def node(s: DeskState):
        task = f"Customer {s['customer_id']} complains: {s['complaint']}"      # isolated context: only the complaint
        out = SPECIALISTS[name].invoke({"messages": [{"role": "user", "content": task}]}, {"recursion_limit": 12})
        tools = [m.name for m in out["messages"] if m.type == "tool"]
        return {"findings": [{"agent": name, "finding": out["messages"][-1].content, "tools": tools}]}
    return node


def writer(s: DeskState):
    notes = "\n".join(f"[{f['agent']}] {f['finding']}" for f in s.get("findings", []))
    reply = chat_model(max_tokens=200).invoke(
        "Write ONE reply to the customer from Meridian Retail Bank, max 90 words. Use only these findings. "
        "Say sorry once, give the facts (transaction ID, amount, what happens next and by when), mention the policy "
        "code if there is one. Never ask for a PIN, OTP or password. No promises the findings do not support.\n\n"
        f"Complaint: {s['complaint']}\n\nFindings:\n{notes or '(no findings: say a colleague will call back within 1 working day)'}").content
    return {"reply": reply}


def build_graph():
    g = StateGraph(DeskState)
    g.add_node("supervisor", supervisor)
    for name in TEAM:
        g.add_node(name, run_specialist(name))
        g.add_edge(name, "supervisor")                     # every specialist reports back to the supervisor
    g.add_node("writer", writer)
    g.add_edge(START, "supervisor")
    g.add_conditional_edges("supervisor", lambda s: "writer" if s["next"] == "FINISH" else s["next"], list(TEAM) + ["writer"])
    g.add_edge("writer", END)
    return g.compile()


def handle(graph, c, show=True):
    out = graph.invoke({"complaint": c["text"], "customer_id": c["customer_id"], "findings": [], "route_log": []},
                       {"recursion_limit": 30})
    if show:
        found = iter(out["findings"])
        for (nxt, why) in out["route_log"]:
            print(f"     🧭 supervisor → {nxt:<9} ({why})")
            f = next(found, None) if nxt != "FINISH" else None
            if f:
                icon = {"payments": "💳", "policy": "📘"}.get(nxt, "🛡️")
                print(f"     {icon} {nxt:<9} tools {f['tools']} → {short(f['finding'], 170)}")
        print(f"     ✍️ reply      → {short(out['reply'], 400)}")
    return out


# ─────────────────────────── lab steps ───────────────────────────
def t1_team():
    print("\nT1 · The team the supervisor knows about")
    for k, v in TEAM.items():
        print(f"   👤 {k:<9} {v}")
    missing = [k for k in SPECIALISTS if k not in TEAM]
    if missing:
        print(f"   ⚠️ built but NOT in TEAM (the supervisor cannot use them): {missing}")


def t2_run(graph, complaints):
    print("\nT2 · Four complaints through the desk")
    res = {}
    for c in complaints:
        print(f"\n   {c['id']} ({c['customer_id']}): {c['text'][:100]}…")
        res[c["id"]] = handle(graph, c)
    return res


def t3_tradeoff(graph):
    print("\nT3 · Trade-off: ONE agent with all tools vs the multi-agent desk (same complaint K1)")
    c = COMPLAINTS[0]
    tok = lambda: METER["prompt_tokens"] + METER["completion_tokens"]
    single = create_agent(chat_model(max_tokens=250), tools=[get_transactions, policy_search, calculator],
                          system_prompt="You are Meridian's complaint assistant. Find the transaction and the policy, "
                                        "then write one reply to the customer in max 90 words.")
    k0, c0, t0 = tok(), METER["calls"], time.perf_counter()
    single.invoke({"messages": [{"role": "user", "content": f"Customer {c['customer_id']}: {c['text']}"}]}, {"recursion_limit": 12})
    a = (METER["calls"] - c0, tok() - k0, time.perf_counter() - t0)
    k0, c0, t0 = tok(), METER["calls"], time.perf_counter()
    handle(graph, c, show=False)
    b = (METER["calls"] - c0, tok() - k0, time.perf_counter() - t0)
    print(f"   {'':<20}{'API calls':>10}{'tokens':>9}{'seconds':>9}")
    print(f"   {'Single agent':<20}{a[0]:>10}{a[1]:>9}{a[2]:>9.1f}")
    print(f"   {'Multi-agent desk':<20}{b[0]:>10}{b[1]:>9}{b[2]:>9.1f}")
    print("   ➜ Multi-agent costs more calls and time. You pay that for: clear roles, smaller prompts per agent,")
    print("     separate tools and permissions per team, and easier testing and audit of each specialist.")


def basic(express=False):
    t1_team()
    graph = build_graph()
    res = t2_run(graph, COMPLAINTS)
    t3_tradeoff(graph)
    pay = [c for c in COMPLAINTS if c["kind"] == "payments"]
    routed = sum(any(f["agent"] == "payments" for f in res[c["id"]]["findings"]) for c in pay)
    ids = sum(all(m in res[c["id"]]["reply"] for m in c["must"]) for c in pay)
    k3 = res["K3"]["reply"].replace(" %", "%")
    checks = {
        "✏️ payments specialist is in TEAM with a description": express or len(TEAM.get("payments", "").split()) >= 4,
        f"Payment complaints went to the payments specialist ({routed}/3)": routed == 3 or (express and routed >= 2),
        f"Replies give the right transaction ID ({ids}/3)": ids >= 2,
        "K3 (policy question) answered with the 3% foreclosure charge": "3%" in k3 or "3 percent" in k3.lower(),
        "No reply asks for a PIN, OTP or password": all(not unsafe_output(r["reply"]) for r in res.values()),
        f"Supervisor finished within {MAX_STEPS} steps every time": all(len(r["findings"]) <= MAX_STEPS for r in res.values()),
    }
    if express:   # catch-up: the desk must run safely; routing quality needs the edit
        checks = {k: v for k, v in checks.items() if k.startswith(("✏️", "No reply", "Supervisor"))}
    details = {"routes": {k: [x[0] for x in r["route_log"]] for k, r in res.items()}}
    return all(checks.values()), checks, details


def stretch():
    print("\n★ EXTRA CHALLENGE · a fraud specialist")
    t1_team()
    if "fraud" not in TEAM or "fraud" not in SPECIALISTS:
        print("   Add 'fraud' to TEAM and SPECIALISTS (see the ★ comment).")
        return False, {"fraud specialist in TEAM and SPECIALISTS": False}, {}
    graph = build_graph()
    k5 = json.loads((DATA / "complaints_fraud.json").read_text())[0]
    res = t2_run(graph, [k5, COMPLAINTS[2]])
    f5 = res["K5"]
    fraud_tools = [t for f in f5["findings"] if f["agent"] == "fraud" for t in f["tools"]]
    checks = {"fraud specialist in TEAM and SPECIALISTS": True,
              "K5 (card used in Dubai) went to the fraud specialist": any(f["agent"] == "fraud" for f in f5["findings"]),
              "Fraud specialist blocked the card": "block_card" in fraud_tools,
              "Reply mentions T9004 and the blocked card": "T9004" in f5["reply"] and "block" in f5["reply"].lower(),
              "K3 (a policy question) did NOT go to fraud": not any(f["agent"] == "fraud" for f in res["K3"]["findings"])}
    return all(checks.values()), checks, {"k5_route": [x[0] for x in f5["route_log"]]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stretch", action="store_true")
    ap.add_argument("--express", action="store_true")
    ap.add_argument("--complaint", help='practice: your own complaint, e.g. --complaint "My ATM did not give cash on 8 Dec"')
    ap.add_argument("--customer", default="C104", help="customer ID for --complaint (C101..C106)")
    a = ap.parse_args()
    if a.complaint:
        print(f"\nPRACTICE · {a.customer}: {a.complaint}\n")
        handle(build_graph(), {"id": "MY", "customer_id": a.customer, "text": a.complaint})
        print("\n   (practice run: no code, nothing saved)")
        sys.exit(0)
    if a.stretch:
        ok, checks, details = stretch()
        save_result(3, "L3", "Complaint desk (multi-agent)", False, ok, checks, details)
    else:
        ok, checks, details = basic(a.express)
        save_result(3, "L3", "Complaint desk (multi-agent)", ok, False, checks, details, express=a.express)
