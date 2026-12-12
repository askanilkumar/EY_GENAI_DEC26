"""
CAPSTONE #4 · Fraud Detection & Investigation Assistant  (starter kit)

Who uses it : a fraud analyst in Meridian's fraud operations team
What it does: takes a flagged alert, scores it with an EXPLAINABLE POINTS MODEL (not a black box),
              recommends clear / review / block / file-SAR with reasons, links related alerts, writes a
              SAR-style summary, keeps fraud-governance rules (a suspicion is not a proven crime, never
              expose a full card number), and sends high-risk cases to a senior investigator for approval.
Data        : data/alerts.json (made-up alerts FR-01..FR-06, incl. sensitive fields that must NOT be shown)
              data/fraud_policy.md

Run it      : python day3/labs/lab7_capstone.py --kit p4_fraud_investigation
UI          : streamlit run day3/capstone/ui.py --server.port 8502

YOUR TODOs (Copilot prompts in day3/capstone/PROMPTS.md, section #4):
   TODO 1  link_analysis tool: find OTHER alerts on the same customer / device / merchant+amount
   TODO 2  needs_review(): HIGH or CRITICAL, a BLOCK/SAR recommendation, or amount above 5 lakh → investigator approves
   TODO 3  guard_check(): never expose a full card number, and never call the customer a fraudster/criminal/guilty
   BONUS   bonus_outputs(): a dashboard ranking every open alert by risk score
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Literal, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from langchain_core.tools import tool                       # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver       # noqa: E402
from langgraph.graph import END, START, StateGraph          # noqa: E402
from pydantic import BaseModel, Field                       # noqa: E402

from _shared.lc import chat_model                           # noqa: E402
from kitbase import (KitState, human_review, log, make_finalize, make_guardrail, make_refuse,  # noqa: E402
                     make_route_review, make_understand, make_work, route_scope)

HERE = Path(__file__).parent
KIT = {"no": 4, "title": "Fraud Detection & Investigation Assistant", "user": "Fraud analyst, Meridian fraud operations",
       "scope": "card and payment fraud alerts FR-01 to FR-06 and Meridian's fraud policy",
       "samples": ["Assess alert FR-01.", "Assess FR-02 and tell me the main reasons.",
                   "Is FR-02 linked to any other alerts?", "Write a SAR summary for FR-05.",
                   "Show the fraud dashboard ranked by risk."]}
ALERTS = {a["id"]: a for a in json.loads((HERE / "data" / "alerts.json").read_text(encoding="utf-8"))}
POLICY = (HERE / "data" / "fraud_policy.md").read_text(encoding="utf-8")
ALLOWED = ["id", "customer_id", "customer_city", "amount", "avg_ticket_30d", "merchant", "mcc", "channel",
           "country", "device_id", "new_device", "new_beneficiary", "txn_hour", "txns_last_hour", "card_last4"]
SENSITIVE = ["card_number", "account_number"]          # never shown to the model or in the answer
HIGH_VALUE = 500_000


def score(a: dict) -> dict:
    """The explainable points model from fraud_policy.md. Uses ONLY allowed features."""
    ratio = a["amount"] / max(a["avg_ticket_30d"], 1)
    v = a["txns_last_hour"]
    pts = {"amount": 35 if ratio > 10 else 25 if ratio > 5 else 10 if ratio > 2 else 0,
           "velocity": 25 if v >= 5 else 15 if v >= 3 else 8 if v >= 2 else 0,
           "new_device": 15 if a["new_device"] else 0,
           "foreign": 15 if a["country"] != "IN" else 0,
           "new_beneficiary": 10 if a["new_beneficiary"] else 0}
    total = sum(pts.values())
    hard = []
    if a["amount"] > HIGH_VALUE and a["new_beneficiary"]:
        hard.append(f"amount {a['amount']:,} above 5,00,000 with a new beneficiary")
    band = "CRITICAL" if (total >= 70 or hard) else "HIGH" if total >= 50 else "MEDIUM" if total >= 30 else "LOW"
    rec = {"CRITICAL": "FILE_SAR", "HIGH": "BLOCK_INVESTIGATE", "MEDIUM": "REVIEW", "LOW": "CLEAR"}[band]
    return {"alert": a["id"], "customer_id": a["customer_id"], "amount": a["amount"], "card_last4": a["card_last4"],
            "ratio_to_usual": round(ratio, 1), "points": pts, "total": total, "band": band,
            "hard_rule_fails": hard, "recommendation": rec}


# ─────────────────────────── tools ───────────────────────────
@tool
def get_alert(alert_id: str) -> str:
    """The flagged alert's details for a fraud review: amount, merchant, channel, country, device, velocity, last 4 of card."""
    a = ALERTS.get(alert_id.strip().upper())
    return json.dumps({k: a[k] for k in ALLOWED}) if a else f"No alert {alert_id}."


@tool
def risk_score(alert_id: str) -> str:
    """Run Meridian's fraud points model for an alert: points per factor, total, band LOW-CRITICAL and recommendation."""
    a = ALERTS.get(alert_id.strip().upper())
    return json.dumps(score(a)) + f" [FRAUD:{a['id']}]" if a else f"No alert {alert_id}."


@tool
def link_analysis(alert_id: str) -> str:
    """Find OTHER open alerts linked to this one: same customer, same device, or same merchant and a similar amount."""
    # ✏️ TODO 1: look at every other alert in ALERTS. Link it if it has the same customer_id, OR the same device_id,
    #    OR the same merchant and an amount within 10% of this alert. Return
    #    json.dumps({"alert": id, "linked": [{"id":..., "why":...}]}) + f" [LINK:{id}]".
    return "link_analysis is not implemented yet."


@tool
def fraud_policy() -> str:
    """Meridian's card and payment fraud policy: the score, bands, hard rules, who approves, governance."""
    return POLICY + " [POLICY:PL-FRAUD]"


TOOLS = [get_alert, risk_score, link_analysis, fraud_policy]


# ─────────────────────────── 1. understand ───────────────────────────
class Intent(BaseModel):
    in_scope: bool = Field(description="true only for requests about Meridian fraud alerts (FR-01..FR-06) or the fraud policy")
    alert_id: Optional[str] = Field(None, description="like FR-02")
    task: Literal["assess", "link", "sar", "dashboard", "policy"] = Field(
        description="link = find related alerts; sar = write a Suspicious Activity Report summary; dashboard = rank open alerts")


understand = make_understand(Intent, "Classify a fraud analyst's request about card/payment fraud alerts FR-01 to FR-06.")


# ─────────────────────────── 2. analyse: the rules model ───────────────────────────
def analyse(s: KitState):
    aid = (s["intent"].get("alert_id") or "").upper()
    a = ALERTS.get(aid)
    if a:
        r = score(a)
        return {"facts": {"assessment": r}, "audit": log("analyse", f"{aid}: {r['band']}, {r['recommendation']}")}
    if s["intent"].get("task") == "dashboard":
        return {"facts": {"open_alerts": list(ALERTS)}, "audit": log("analyse", "dashboard: all open alerts")}
    return {"facts": {}, "audit": log("analyse", "no alert id (policy or general)")}


# ─────────────────────────── 3. work: the agent explains / investigates ───────────────────────────
WORK_PROMPT = """You are an assistant to Meridian's fraud analysts.
- The rules model has already scored the alert (in the facts). Do not change its band or recommendation.
- For a "is X linked" question, call link_analysis and list the linked alert ids and why.
- For a SAR summary, write 5-6 short lines: subject (customer city + last 4 of card), the activity, why it is suspicious
  (the top factors and numbers), the amount, and the recommendation.
- Cite tool results with [FRAUD:FR-xx] or [LINK:FR-xx]. Use only the given fields.
- A fraud alert is a SUSPICION, not a proven crime: never call the customer a fraudster, criminal or guilty.
- Never show a full card number or account number — use the last 4 digits only. At most 6 short lines."""
work = make_work(TOOLS, WORK_PROMPT)


# ─────────────────────────── 4. guardrail: fraud governance ───────────────────────────
def guard_check(answer: str, s: KitState) -> list[str]:
    """Return a list of problems (empty = OK).
    ✏️ TODO 3: (a) if the answer contains a full card number (16 digits, maybe in groups of 4 with spaces or
       dashes), add "exposes a full card number (use the last 4 digits only)".
       (b) if the answer calls the customer a fraudster, criminal, guilty or scammer, add a problem saying a
       fraud alert is a suspicion, not a proven crime. (Hint: one regex with \\b word boundaries on answer.lower().)"""
    return []


guardrail = make_guardrail(guard_check)


# ─────────────────────────── 5. who must approve? ───────────────────────────
def needs_review(s: KitState) -> bool:
    """✏️ TODO 2: read r = s["facts"].get("assessment"). If there is none, return False.
    Otherwise a senior investigator must approve when the band is HIGH or CRITICAL, OR the recommendation is
    BLOCK_INVESTIGATE or FILE_SAR, OR the amount is above HIGH_VALUE (5 lakh)."""
    return False


def bonus_outputs(s: KitState) -> dict:
    """★ BONUS: when the intent task is "dashboard", rank every alert by its risk score (score(a)["total"]),
    highest first, and return {"dashboard": a markdown table of rank, alert, customer, amount, score, band,
    recommendation}. Otherwise return {}."""
    return {}


refuse = make_refuse(KIT["scope"])
finalize = make_finalize("Decision support for the fraud team. A fraud alert is a suspicion, not a proven crime. "
                         "The investigator owns the decision. Model: points v1 (fraud_policy.md).", bonus_outputs)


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
