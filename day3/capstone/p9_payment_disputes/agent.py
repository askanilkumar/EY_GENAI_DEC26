"""
CAPSTONE #9 · Payments Exception, Dispute & Chargeback Resolution Agent  (starter kit)

Who uses it : a Payments Operations analyst at Meridian
What it does: reads a dispute case (UPI, card, ATM, wire), classifies it WITH RULES, gathers evidence
              (related transactions, policy, SLA clock and compensation), recommends the resolution
              path, drafts the customer message, and routes high-risk cases to a senior ops reviewer.
Data        : data/cases.json (D-301..D-307), data/events.json, data/dispute_policy.md · "today" = 12 Dec 2026

Run it      : python day3/labs/lab7_capstone.py --kit p9_payment_disputes
UI          : streamlit run day3/capstone/ui.py --server.port 8502

YOUR TODOs (Copilot prompts in day3/capstone/PROMPTS.md, section #9):
   TODO 1  sla_status(): days late after the TAT and compensation of 100 rupees per day of delay
   TODO 2  needs_review(): high value (above 1 lakh), wire / settlement, fraud, or compensation due → senior ops
   TODO 3  guard_check(): the customer message must quote the case ID and must not promise a refund "today / immediately"
   BONUS   find_patterns tool: recurring failure patterns (e.g. one merchant with many duplicate debits) + a preventive control
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Literal, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from langchain_core.tools import tool                       # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver       # noqa: E402
from langgraph.graph import END, START, StateGraph          # noqa: E402
from pydantic import BaseModel, Field                       # noqa: E402

from kitbase import (KitState, human_review, log, make_finalize, make_guardrail, make_refuse,  # noqa: E402
                     make_route_review, make_understand, make_work, route_scope)

HERE = Path(__file__).parent
KIT = {"no": 9, "title": "Payments Dispute & Chargeback Resolution Agent", "user": "Payments Operations analyst, Meridian",
       "scope": "payment dispute cases D-301 to D-307 (UPI, card, ATM, wire) and the disputes policy",
       "samples": ["Case D-301: UPI money debited but the payment failed. What should we do?", "Resolve case D-302.",
                   "Case D-303: what is the resolution path?", "Investigate case D-305.",
                   "What recurring failure patterns do you see, and what preventive control do you suggest?"]}
TODAY = date(2026, 12, 12)
CASES = {c["case_id"]: c for c in json.loads((HERE / "data" / "cases.json").read_text())}
EVENTS = json.loads((HERE / "data" / "events.json").read_text())
POLICY = {sec.partition("\n")[0].strip(): sec.partition("\n")[2].strip()
          for sec in re.split(r"\n## ", (HERE / "data" / "dispute_policy.md").read_text(encoding="utf-8"))[1:]}
TAT_DAYS = {"failed_debit": 1, "atm_not_dispensed": 5}
HIGH_VALUE = 100_000


# ─────────────────────────── rules ───────────────────────────
def related(case) -> list[dict]:
    """Same customer + merchant + amount within 10 minutes = a possible duplicate debit."""
    me = next((e for e in EVENTS if e["txn_id"] == case["txn_id"]), None)
    if not me:
        return []
    t = datetime.fromisoformat(me["time"])
    return [e for e in EVENTS if e["txn_id"] != me["txn_id"] and e["customer"] == me["customer"] and e["merchant"] == me["merchant"]
            and e["amount"] == me["amount"] and abs((datetime.fromisoformat(e["time"]) - t).total_seconds()) <= 600]


def classify(case) -> str:
    d = case["description"].lower()
    if "did not make" in d or "not me" in d:
        return "fraud"
    if case["channel"] == "ATM":
        return "atm_not_dispensed"
    if case["status"] == "FAILED_DEBITED":
        return "failed_debit"
    if case["channel"] in ("WIRE", "NEFT"):
        return "settlement_mismatch"
    if case["status"] == "REFUND_PROMISED":
        return "refund_request"
    if related(case):
        return "duplicate_debit"
    return "chargeback"


def sla_status(case, issue) -> dict:
    """Days since the transaction, the TAT, days late and the compensation due.
    ✏️ TODO 1: if the issue has a TAT (TAT_DAYS), days_late = max(0, days - TAT); compensation = 100 rupees x days_late.
       Today the function returns days_late 0 and compensation 0 for every case."""
    days = (TODAY - date.fromisoformat(case["txn_date"])).days
    tat = TAT_DAYS.get(issue)
    return {"days_since_txn": days, "tat_days": tat, "days_late": 0, "compensation_due": 0}


# ─────────────────────────── tools ───────────────────────────
@tool
def get_case(case_id: str) -> str:
    """The dispute case: customer, channel, amount, transaction id, merchant, date, status, error and description."""
    c = CASES.get(case_id.strip().upper())
    return json.dumps(c) + f" [CASE:{c['case_id']}]" if c else f"No case {case_id}."


@tool
def related_transactions(case_id: str) -> str:
    """Other debits with the same customer, merchant and amount within 10 minutes (possible duplicates)."""
    c = CASES.get(case_id.strip().upper())
    return json.dumps(related(c)) + f" [TXN:{c['txn_id']}]" if c else f"No case {case_id}."


@tool
def policy_lookup(issue_type: str) -> str:
    """Meridian's disputes policy for one issue type: failed_debit, atm_not_dispensed, duplicate_debit, chargeback,
    refund_request, settlement_mismatch, fraud, or 'Customer communication'."""
    key = next((k for k in POLICY if k.lower() == issue_type.strip().lower()), None)
    return f"{POLICY[key]} [POLICY:{key}]" if key else "Policy sections: " + ", ".join(POLICY)


@tool
def sla_check(case_id: str) -> str:
    """The SLA clock for a case: days since the transaction, the TAT, days late and compensation due."""
    c = CASES.get(case_id.strip().upper())
    return json.dumps(sla_status(c, classify(c))) + f" [SLA:{c['case_id']}]" if c else f"No case {case_id}."


# ★ BONUS: write a tool find_patterns() -> str that looks at ALL of EVENTS, finds merchants where 2 or more
#   different customers had duplicate debits (same customer + merchant + amount within 10 minutes), and
#   returns them with a suggested preventive control. Add it to TOOLS.
TOOLS = [get_case, related_transactions, policy_lookup, sla_check]


# ─────────────────────────── 1. understand ───────────────────────────
class Intent(BaseModel):
    in_scope: bool = Field(description="true only for requests about payment dispute cases, failed or duplicate payments, chargebacks, refunds, wires, payment failure patterns or the disputes policy")
    case_id: Optional[str] = Field(None, description="like D-301, if given")
    task: Literal["resolve", "customer_message", "patterns", "policy"] = Field(description="patterns = recurring failures across many cases")


understand = make_understand(Intent, "Classify a Payments Operations analyst's request about dispute cases D-301 to D-307.")


# ─────────────────────────── 2. analyse ───────────────────────────
def analyse(s: KitState):
    cid = (s["intent"].get("case_id") or "").upper()
    c = CASES.get(cid)
    if not c:
        return {"facts": {"note": "no single case; use the tools"}, "audit": log("analyse", "no case id")}
    issue = classify(c)
    facts = {"case": c, "issue_type": issue, "related": related(c), "sla": sla_status(c, issue),
             "high_value": c["amount"] > HIGH_VALUE}
    return {"facts": facts, "audit": log("analyse", f"{cid}: {issue}, SLA {facts['sla']}")}


# ─────────────────────────── 3. work ───────────────────────────
WORK_PROMPT = """You are a Payments Operations assistant at Meridian Retail Bank.
- The rules engine has classified the case and computed the SLA (facts). Trust them.
- Use policy_lookup for the issue type and give: 1) what happened, 2) the resolution path with the policy,
  3) the SLA / compensation, 4) a 2-3 sentence message to the customer that quotes the case ID.
- Cite tags like [CASE:D-301], [POLICY:failed_debit], [SLA:D-301]. Never ask for an OTP, PIN or password.
- Never promise a refund before the policy allows it. At most 10 short lines."""
work = make_work(TOOLS, WORK_PROMPT)


# ─────────────────────────── 4. guardrail ───────────────────────────
def guard_check(answer: str, s: KitState) -> list[str]:
    """Return a list of problems (empty = OK).
    ✏️ TODO 3: (a) if there is a case in s["facts"], its case_id must appear in the answer;
       (b) a sentence that mentions a refund must not promise it "today", "immediately", "right away" or "within an hour".
       Return e.g. ["case ID D-301 missing", "promises an immediate refund"]."""
    return []


guardrail = make_guardrail(guard_check)


# ─────────────────────────── 5. who must approve? ───────────────────────────
def needs_review(s: KitState) -> bool:
    """✏️ TODO 2: a senior ops reviewer must approve when: the amount is above HIGH_VALUE, the issue is
    fraud or settlement_mismatch, or compensation is due (s["facts"]["sla"]["compensation_due"] > 0).
    Today only fraud goes to review."""
    return (s.get("facts") or {}).get("issue_type") == "fraud"


def bonus_outputs(s: KitState) -> dict:
    return {}


refuse = make_refuse(KIT["scope"])
finalize = make_finalize("AI-assisted triage. Reversals, refunds and chargebacks are executed only by Payments Operations.", bonus_outputs)


def build_graph(checkpointer=None):
    g = StateGraph(KitState)
    for name, fn in [("understand", understand), ("refuse", refuse), ("analyse", analyse), ("work", work),
                     ("guardrail", guardrail), ("human_review", human_review), ("finalize", finalize)]:
        g.add_node(name, fn)
    g.add_edge(START, "understand")
    g.add_conditional_edges("understand", route_scope, ["analyse", "refuse"])
    g.add_edge("refuse", END)
    g.add_edge("analyse", "work")
    g.add_edge("work", "guardrail")
    g.add_conditional_edges("guardrail", make_route_review(needs_review), ["human_review", "finalize"])
    g.add_edge("human_review", "finalize")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer or InMemorySaver())
