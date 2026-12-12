"""Meridian Retail Bank — tools and data used by the Day 3 labs (all data is made up).

Every @tool is a normal Python function. The model only sees its NAME, its
DOCSTRING and its ARGUMENTS, and uses them to decide when to call it.
"""
from __future__ import annotations

import ast
import json
import operator
import sys
from pathlib import Path

from langchain_core.tools import tool

from . import DAY3, ROOT

DATA = DAY3 / "labs" / "data"
CUSTOMERS = {c["customer_id"]: c for c in json.loads((DATA / "customers.json").read_text())}
TXNS = json.loads((DATA / "transactions.json").read_text())

# Meridian's loan rules (simple version of the credit policy)
FOIR_LIMIT = 50          # % of monthly income that can go to EMIs
FOIR_HARD_LIMIT = 60     # above this: decline
MIN_SCORE = 650          # below this: decline
REVIEW_SCORE = 700       # 650-699: a person must review
HIGH_VALUE = 1_000_000   # 10 lakh rupees


def rate_for(score: int) -> float:
    """Interest rate (% a year) from the credit score band."""
    return 10.5 if score >= 750 else 12.5 if score >= 700 else 14.5 if score >= 650 else 16.0


def emi_amount(principal: float, annual_rate_percent: float, years: float) -> float:
    r, n = annual_rate_percent / 12 / 100, int(round(years * 12))
    return principal * r * (1 + r) ** n / ((1 + r) ** n - 1)


def money(x: float) -> str:
    """12,345 style (Indian lakh commas are nicer, but this is easy to read for everyone)."""
    return f"{x:,.0f}"


# ─────────────────────────── tools ───────────────────────────
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.Mod: operator.mod}


def _calc(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_calc(node.left), _calc(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_calc(node.operand))
    raise ValueError("only numbers and + - * / % ** ( ) are allowed")


@tool
def calculator(expression: str) -> str:
    """Do arithmetic exactly. Input is a maths expression like '240000 * 3 / 100' or '(18500 + 14192) / 60000 * 100'."""
    try:
        return f"{expression} = {_calc(ast.parse(expression.replace(',', ''), mode='eval').body):,.2f}"
    except Exception as e:
        return f"Could not calculate '{expression}': {e}"


@tool
def emi_calculator(principal: float, annual_rate_percent: float, years: float) -> str:
    """Monthly EMI for a loan. principal in rupees, annual_rate_percent like 11 for 11%, years like 3."""
    emi = emi_amount(principal, annual_rate_percent, years)
    return f"EMI = {money(emi)} rupees a month for {int(round(years * 12))} months"


@tool
def get_customer(customer_id: str) -> str:
    """Look up a Meridian customer by ID (like C102): name, monthly income, existing EMIs, credit score, KYC status, personal loan outstanding."""
    c = CUSTOMERS.get(customer_id.strip().upper())
    if not c:
        return f"No customer with ID {customer_id}."
    return json.dumps({k: c[k] for k in ("customer_id", "name", "monthly_income", "existing_emi", "credit_score",
                                          "kyc_status", "personal_loan_outstanding")})


@tool
def get_transactions(customer_id: str) -> str:
    """List a customer's recent transactions (UPI, card, ATM, NEFT) with status, error code and reversal status."""
    rows = [t for t in TXNS if t["customer_id"] == customer_id.strip().upper()]
    return json.dumps(rows) if rows else f"No recent transactions for {customer_id}."


_INDEX = None


def policy_hits(query: str, k: int = 2, role: str = "Staff"):
    """Day 2's hybrid search over the 21 Meridian policies (filter + BM25 + vector). No LLM call."""
    global _INDEX
    day2 = str(ROOT / "day2")
    if day2 not in sys.path:
        sys.path.insert(0, day2)
    from rag.kb import load_folder
    from rag.pipeline import Result, get_index, preset, retrieve
    cfg = preset("3 + Section chunks + hybrid")
    if _INDEX is None:
        _INDEX = get_index(load_folder(), cfg)
    res = Result(query, cfg)
    retrieve(_INDEX, query, cfg, role, res, pool=k)
    return res.hits[:k]


@tool
def policy_search(query: str) -> str:
    """Search Meridian Retail Bank's official policy documents (loans, foreclosure charges, fixed deposits, UPI errors, ATM, fraud, complaints, KYC, cards). Use it for any question about bank rules, charges, limits or timelines. Returns the matching policy text with its code, like POL-007."""
    hits = policy_hits(query)
    return "\n".join(f"[{h['chunk'].citation}] {h['chunk'].text}" for h in hits) or "No policy found."
