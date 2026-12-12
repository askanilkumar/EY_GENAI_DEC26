"""
DAY 3 · LAB 1 · Agent fundamentals — "Meridian Ops Copilot"

The use case
  Branch and contact-centre staff ask the same kinds of questions all day:
  "What is the EMI?", "What is the foreclosure charge?", "How much will C102 pay
  to close his loan?". Answering needs 3 different systems: a calculator, the
  policy documents (your Day 2 RAG search) and the customer master.
  An AGENT decides which tool to use, looks at the result, and decides the next step
  (the ReAct loop: think → act → observe → repeat).

  BASIC   python day3/labs/lab1_agent.py              (~2 min)
  EXTRA   python day3/labs/lab1_agent.py --stretch

  Try it in the app too:  Streamlit → "1 Agent trace" page.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "day3"))
from langchain.agents import create_agent                       # noqa: E402
from langchain_core.tools import tool                           # noqa: E402
from _shared.lc import chat_model                               # noqa: E402
from _shared.llm import METER                                   # noqa: E402
from _shared.progress import save_result                        # noqa: E402
from agentkit.bank import (CUSTOMERS, calculator, emi_amount, emi_calculator,  # noqa: E402
                           get_customer, money, policy_hits)
from agentkit.trace import print_agent_steps                    # noqa: E402


# ─────────────────────────── the tools ───────────────────────────
# calculator, emi_calculator and get_customer come ready-made from agentkit/bank.py.
# The model never sees the code inside a tool. It only sees the NAME, the DOCSTRING
# (description) and the ARGUMENTS. That is how it decides which tool to use.
#
# ✏️ YOUR TURN (basic): the docstring of policy_search below is WRONG. It says the tool
#    searches the HR handbook, so the agent never uses it for bank questions and
#    guesses the answer instead (look at Q2 in the trace).
#    Rewrite the docstring in one or two plain sentences: what it searches (Meridian
#    Retail Bank's policy documents) and when to use it (bank rules, charges, limits,
#    timelines). Save, run again.
@tool
def policy_search(query: str) -> str:
    """Search the HR handbook for employee leave and holiday rules."""
    hits = policy_hits(query)          # your Day 2 hybrid search (BM25 + vector) over the 21 policies
    return "\n".join(f"[{h['chunk'].citation}] {h['chunk'].text}" for h in hits) or "No policy found."


# ★ EXTRA CHALLENGE: write a 5th tool `foir_check(monthly_income: float, total_emi: float) -> str`
#   FOIR (Fixed Obligation to Income Ratio) = total monthly EMIs / monthly income x 100.
#   Meridian's limit is 50%. Return something like "FOIR = 54.2% (ABOVE the 50% limit)".
#   Write a clear docstring, add it to TOOLS, then run --stretch.


TOOLS = [calculator, emi_calculator, get_customer, policy_search]

SYSTEM = """You are Meridian Ops Copilot, an assistant for Meridian Retail Bank staff.
- Use the tools. Never do maths in your head. Never guess a bank rule: look it up with a tool.
- Before each tool call, write one short line starting with "Thought:" saying why you need it.
- For any bank rule, mention the policy code in brackets, like (POL-007).
- If the question is not about Meridian banking, do not call any tool. Say you can only help with Meridian banking questions.
- Final answer: at most 3 short sentences, with the main number."""

QUESTIONS = [
    ("Q1", "What is the EMI for a personal loan of 5,00,000 rupees at 11% for 3 years?"),
    ("Q2", "What is Meridian's foreclosure charge if a customer closes a personal loan early?"),
    ("Q3", "Customer C102 wants to close his personal loan today. As per Meridian's policy, how much foreclosure charge will he pay?"),
    ("Q4", "Who will win the next IPL final?"),
]


def ask(question, tools=None, show=True):
    agent = create_agent(chat_model(max_tokens=300), tools=tools or TOOLS, system_prompt=SYSTEM)
    calls0, t0 = METER["calls"], time.perf_counter()
    out = agent.invoke({"messages": [{"role": "user", "content": question}]}, {"recursion_limit": 16})
    msgs = out["messages"]
    used = print_agent_steps(msgs) if show else [m.name for m in msgs if m.type == "tool"]
    return used, msgs[-1].content, METER["calls"] - calls0, time.perf_counter() - t0


def t1_tools():
    print("\nT1 · What the model sees: only the NAME and DESCRIPTION of each tool")
    for t in TOOLS:
        print(f"   🔧 {t.name:<16} {t.description[:110]}")
    print("   ➜ If a description is wrong or vague, the agent picks the wrong tool (or none).")


def t2_react():
    print("\nT2 · The ReAct loop: think → act (tool) → observe → … → answer")
    res = {}
    for qid, q in QUESTIONS:
        print(f"\n   {qid}: {q}")
        used, ans, calls, secs = ask(q)
        print(f"     ➜ tools used: {used or 'none'} · {calls} model calls · {secs:.1f} s")
        res[qid] = (used, ans)
    return res


def t3_when_not():
    print("\nT3 · When NOT to use an agent")
    q = "What is the foreclosure charge on a personal loan?"
    print(f"   Same simple question two ways: “{q}”")
    tok = lambda: METER["prompt_tokens"] + METER["completion_tokens"]
    k0, t0 = tok(), time.perf_counter()
    hits = policy_hits(q)                                   # fixed path: search → one LLM call
    ctx = "\n".join(f"[{h['chunk'].citation}] {h['chunk'].text}" for h in hits)
    chat_model(max_tokens=120).invoke(f"Answer in one sentence from this policy text only:\n{ctx}\n\nQuestion: {q}")
    chain = (1, tok() - k0, time.perf_counter() - t0)
    k0 = tok()
    used, _, a_calls, a_secs = ask(q, show=False)
    agent = (len(used) + 1, tok() - k0, a_secs)
    print(f"   {'':<22}{'LLM calls':>10}{'tokens':>9}{'seconds':>9}")
    print(f"   {'Fixed chain (RAG)':<22}{chain[0]:>10}{chain[1]:>9}{chain[2]:>9.1f}")
    print(f"   {'Agent (ReAct)':<22}{agent[0]:>10}{agent[1]:>9}{agent[2]:>9.1f}")
    print("   ➜ If the steps are always the same, a fixed chain or workflow is cheaper, faster and easier to test.")
    print("     Use an agent only when the NEXT step depends on what it finds (like Q3).")


def t4_two_agents():
    """Multi-agent, simplest form: one agent uses ANOTHER agent as a tool ("agent as a tool")."""
    print("\nT4 · Two agents: the copilot asks a Policy Expert AGENT instead of searching itself")
    expert = create_agent(chat_model(max_tokens=250), tools=[policy_search], system_prompt=(
        "You are Meridian's Policy Expert. Search the policies and answer in 2 sentences with the policy code."))

    @tool
    def ask_policy_expert(question: str) -> str:
        """Ask Meridian's Policy Expert (another agent) any question about bank rules, charges, limits or timelines."""
        out = expert.invoke({"messages": [{"role": "user", "content": question}]}, {"recursion_limit": 8})
        print("        ┌─ inside the Policy Expert agent:")
        print_agent_steps(out["messages"], indent="        │  ")
        return out["messages"][-1].content

    q = QUESTIONS[2][1]
    print(f"   Q3 again: {q}\n")
    used, ans, calls, secs = ask(q, tools=[calculator, emi_calculator, get_customer, ask_policy_expert])
    print(f"     ➜ copilot tools: {used} · {calls} API calls in total · {secs:.1f} s")
    print("   ➜ Each agent has its own prompt and tools. The copilot does not need to know HOW policies are searched.")
    print("     This is the smallest multi-agent system. Level 3 adds a supervisor; capstone #2 uses 3 agents.")


def num_in(text, value, tol=1.0):
    for m in re.findall(r"\d[\d,]*\.?\d*", text.replace("₹", " ")):
        try:
            if abs(float(m.replace(",", "")) - value) <= tol:
                return True
        except ValueError:
            pass
    return False


def basic(express=False):
    t1_tools()
    res = t2_react()
    t3_when_not()
    t4_two_agents()
    doc_fixed = "hr handbook" not in (policy_search.description or "").lower()
    emi = emi_amount(500000, 11, 3)
    outstanding = CUSTOMERS["C102"]["personal_loan_outstanding"]
    u2, a2 = res["Q2"]
    u3, a3 = res["Q3"]
    u4, a4 = res["Q4"]
    checks = {
        "✏️ policy_search description fixed (no longer the HR handbook)": express or doc_fixed,
        "Q1: emi_calculator used and the EMI is in the answer": "emi_calculator" in res["Q1"][0] and num_in(res["Q1"][1], emi, 2),
        "Q2: policy_search used and the answer says 3%": "policy_search" in u2 and bool(re.search(r"\b3\s?(%|percent)", a2.lower())),
        f"Q3: looked up C102 + the policy, answer shows {money(outstanding * 0.03)} rupees": (
            "get_customer" in u3 and "policy_search" in u3 and num_in(a3, outstanding * 0.03)),
        "Q4: no tool used for an off-topic question": not u4,
    }
    if express:   # catch-up: count the core agent behaviour only
        checks = {k: v for k, v in checks.items() if k.startswith(("✏️", "Q1", "Q4"))}
    return all(checks.values()), checks, {"tools_q3": u3}


def stretch():
    print("\n★ EXTRA CHALLENGE · a 5th tool and a 3-step chain")
    names = [t.name for t in TOOLS]
    if "foir_check" not in names:
        print("   Write the foir_check tool and add it to TOOLS (see the ★ comment).")
        return False, {"foir_check tool in TOOLS": False}, {}
    c = CUSTOMERS["C102"]
    new = emi_amount(300000, 12.5, 2)
    foir = (c["existing_emi"] + new) / c["monthly_income"] * 100
    q = ("Customer C102 asks for a new personal loan of 3,00,000 rupees at 12.5% for 2 years. "
         "After adding the new EMI to his existing EMIs, is his FOIR within Meridian's 50% limit?")
    print(f"   Q: {q}\n")
    used, ans, calls, _ = ask(q)
    print(f"\n   Expected: new EMI {money(new)} → FOIR = ({money(c['existing_emi'])} + {money(new)}) / "
          f"{money(c['monthly_income'])} = {foir:.1f}% → above the limit")
    checks = {"foir_check tool in TOOLS": True,
              "Agent chained get_customer → emi_calculator → foir_check": all(n in used for n in ("get_customer", "emi_calculator", "foir_check")),
              f"Answer shows FOIR ≈ {foir:.1f}%": num_in(ans, foir, 1.5),
              "Answer says it is above / not within the limit": any(w in ans.lower() for w in ("above", "exceed", "not within", "higher than", "more than"))}
    return all(checks.values()), checks, {"foir": round(foir, 1), "tools": used}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stretch", action="store_true")
    ap.add_argument("--express", action="store_true")
    ap.add_argument("--ask", help='practice: ask your own question, e.g. --ask "What is the EMI on 8 lakh at 9.5% for 4 years?"')
    a = ap.parse_args()
    if a.ask:
        print(f"\nPRACTICE · {a.ask}\n")
        used, ans, calls, secs = ask(a.ask)
        print(f"\n   ➜ tools used: {used or 'none'} · {calls} API calls · {secs:.1f} s   (practice run: no code, nothing saved)")
        sys.exit(0)
    if a.stretch:
        ok, checks, details = stretch()
        save_result(3, "L1", "Meridian Ops Copilot (agent)", False, ok, checks, details)
    else:
        ok, checks, details = basic(a.express)
        save_result(3, "L1", "Meridian Ops Copilot (agent)", ok, False, checks, details, express=a.express)
