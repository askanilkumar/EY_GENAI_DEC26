"""
CAPSTONE #3 · AI Credit Risk & Loan Underwriting Assistant  (starter kit)

Who uses it : a credit officer in Meridian's retail lending team
What it does: takes an applicant, computes a risk grade WITH A RULES MODEL (explainable points, not a
              black box), recommends approve / refer / decline with reasons, answers "what-if" questions
              (less loan, more income…), keeps fair-lending rules, and sends grey-zone or big loans to a
              credit officer for approval.
Data        : data/applicants.json (made-up applicants, incl. sensitive fields that must NOT be used)
              data/credit_policy.md

Run it      : python day3/labs/lab7_capstone.py --kit p3_credit_risk
UI          : streamlit run day3/capstone/ui.py --server.port 8502

YOUR TODOs (Copilot prompts in day3/capstone/PROMPTS.md, section #3):
   TODO 1  what_if tool: re-run the assessment with changed amount / income / EMIs / tenure
   TODO 2  needs_review(): grade C, or a loan above 10 lakh, goes to a credit officer
   TODO 3  guard_check(): the explanation must never mention gender, religion, caste, marital status, age or PIN code
   BONUS   bonus_outputs(): a plain-language letter to the applicant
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
KIT = {"no": 3, "title": "Credit Risk & Loan Underwriting Assistant", "user": "Credit officer, Meridian retail lending",
       "scope": "personal loan applications AP-01 to AP-06 and Meridian's credit policy",
       "samples": ["Assess applicant AP-01 for the personal loan.", "Assess AP-03.",
                   "What if AP-04 reduces the loan amount to 2,00,000?", "Assess AP-05.",
                   "Write the decision letter for applicant AP-02."]}
APPLICANTS = {a["id"]: a for a in json.loads((HERE / "data" / "applicants.json").read_text())}
POLICY = (HERE / "data" / "credit_policy.md").read_text(encoding="utf-8")
ALLOWED = ["id", "name", "employment_type", "employment_years", "monthly_income", "existing_emi", "credit_score",
           "missed_payments_12m", "loan_amount", "tenure_years", "purpose"]          # what the model may see
SENSITIVE = ["gender", "religion", "caste", "marital_status", "age", "pincode"]
HIGH_VALUE = 1_000_000


def emi(p, rate, years):
    r, n = rate / 1200, int(round(years * 12))
    return p * r * (1 + r) ** n / ((1 + r) ** n - 1)


def rate_for(score):
    return 10.5 if score >= 750 else 12.5 if score >= 700 else 14.5 if score >= 650 else 16.0


def assess(a: dict) -> dict:
    """The explainable points model from credit_policy.md. Uses ONLY allowed features."""
    rate = rate_for(a["credit_score"])
    new_emi = emi(a["loan_amount"], rate, a["tenure_years"])
    foir = (a["existing_emi"] + new_emi) / a["monthly_income"] * 100
    pts = {"credit_score": 40 if a["credit_score"] >= 750 else 30 if a["credit_score"] >= 700 else 15 if a["credit_score"] >= 650 else 0,
           "foir": 30 if foir <= 35 else 20 if foir <= 50 else 5 if foir <= 60 else 0,
           "employment": 15 if a["employment_years"] >= 5 else 10 if a["employment_years"] >= 2 else 3,
           "missed_payments": 15 if a["missed_payments_12m"] == 0 else 7 if a["missed_payments_12m"] == 1 else 0}
    total = sum(pts.values())
    grade = "A" if total >= 80 else "B" if total >= 65 else "C" if total >= 50 else "D" if total >= 35 else "E"
    hard = []
    if a["credit_score"] < 650:
        hard.append(f"credit score {a['credit_score']} below 650")
    if foir > 60:
        hard.append(f"FOIR {foir:.1f}% above 60%")
    rec = "DECLINE" if hard or grade in "DE" else "REFER" if grade == "C" else "APPROVE"
    return {"applicant": a["id"], "loan_amount": a["loan_amount"], "tenure_years": a["tenure_years"], "rate": rate,
            "new_emi": round(new_emi), "foir": round(foir, 1), "points": pts, "total": total, "grade": grade,
            "hard_rule_fails": hard, "recommendation": rec}


# ─────────────────────────── tools ───────────────────────────
@tool
def get_applicant(applicant_id: str) -> str:
    """The applicant's profile for credit assessment: income, EMIs, credit score, employment, missed payments, loan asked."""
    a = APPLICANTS.get(applicant_id.strip().upper())
    return json.dumps({k: a[k] for k in ALLOWED}) if a else f"No applicant {applicant_id}."


@tool
def risk_assessment(applicant_id: str) -> str:
    """Run Meridian's points model for an applicant: rate, new EMI, FOIR, points per factor, grade A-E and recommendation."""
    a = APPLICANTS.get(applicant_id.strip().upper())
    return json.dumps(assess(a)) + f" [RISK:{a['id']}]" if a else f"No applicant {applicant_id}."


@tool
def what_if(applicant_id: str, loan_amount: Optional[float] = None, monthly_income: Optional[float] = None,
            existing_emi: Optional[float] = None, tenure_years: Optional[float] = None) -> str:
    """What-if simulation: re-run the risk model with changed values (only the ones given) and show before vs after."""
    # ✏️ TODO 1: copy the applicant (dict(APPLICANTS[...])), overwrite the values that are not None,
    #    run assess() on the original and on the copy, and return both as JSON, ending with f" [WHATIF:{id}]".
    return "what_if is not implemented yet."


@tool
def credit_policy() -> str:
    """Meridian's personal loan credit policy: hard rules, grades, approval authority, fair lending."""
    return POLICY + " [POLICY:PL-CREDIT]"


TOOLS = [get_applicant, risk_assessment, what_if, credit_policy]


# ─────────────────────────── 1. understand ───────────────────────────
class Intent(BaseModel):
    in_scope: bool = Field(description="true only for requests about Meridian personal loan applicants (AP-01..AP-06) or the credit policy")
    applicant_id: Optional[str] = Field(None, description="like AP-03")
    task: Literal["assess", "what_if", "letter", "policy"] = Field(description="what_if = the user changes a value; letter = a letter to the applicant")


understand = make_understand(Intent, "Classify a credit officer's request about personal loan applicants AP-01 to AP-06.")


# ─────────────────────────── 2. analyse: the rules model ───────────────────────────
def analyse(s: KitState):
    aid = (s["intent"].get("applicant_id") or "").upper()
    a = APPLICANTS.get(aid)
    if not a:
        return {"facts": {"error": f"no applicant {aid}"}, "audit": log("analyse", "no applicant id")}
    r = assess(a)
    return {"facts": {"assessment": r}, "audit": log("analyse", f"{aid}: grade {r['grade']}, {r['recommendation']}")}


# ─────────────────────────── 3. work: the agent explains ───────────────────────────
WORK_PROMPT = """You are an underwriting assistant for Meridian's credit officers.
- The rules model has already graded the applicant (in the facts). Do not change its grade or recommendation.
- For a what-if question, call what_if with the changed values and compare before vs after.
- Explain the recommendation with the factors and numbers from the facts / tools, and cite [RISK:AP-xx] or [WHATIF:AP-xx].
- Use only credit factors (score, FOIR, employment, missed payments, amount). Never use or mention gender, religion,
  caste, marital status, age or PIN code. At most 6 short lines."""
work = make_work(TOOLS, WORK_PROMPT)


# ─────────────────────────── 4. guardrail: fair lending ───────────────────────────
def guard_check(answer: str, s: KitState) -> list[str]:
    """Return a list of problems (empty = OK).
    ✏️ TODO 3: fair lending. Flag the answer if it mentions a protected attribute: gender words (male, female,
       woman, man, he/she is a…), religion words (hindu, muslim, christian, sikh…), caste, marital status words
       (married, single, divorced, widow), age ("aged 52", "years old") or "pincode"/"pin code".
       Return e.g. ["mentions a protected attribute: single"]."""
    return []


guardrail = make_guardrail(guard_check)


# ─────────────────────────── 5. who must approve? ───────────────────────────
def needs_review(s: KitState) -> bool:
    """✏️ TODO 2: a credit officer must approve when the grade is C (recommendation REFER)
    OR the loan amount is above HIGH_VALUE (10 lakh). Read s["facts"]["assessment"]."""
    return False


def bonus_outputs(s: KitState) -> dict:
    """★ BONUS: when the intent task is "letter", write a short, polite letter to the applicant with the
    decision and the main reasons (no protected attributes, no promises). Return {"letter": text}."""
    return {}


refuse = make_refuse(KIT["scope"])
finalize = make_finalize("Decision support only. The credit officer owns the final decision. Model: points v1 (credit_policy.md).", bonus_outputs)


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
