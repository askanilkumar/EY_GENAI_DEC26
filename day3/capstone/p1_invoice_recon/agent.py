"""
CAPSTONE #1 · Intelligent Invoice & Expense Reconciliation Agent  (starter kit)

Who uses it : an Accounts Payable (AP) analyst in Meridian's finance operations
What it does: three-way match (invoice ↔ purchase order ↔ goods receipt), finds duplicates and
              double payments in the bank statement, explains each exception in plain words, and
              sends every exception to the AP manager for approval. Only clean invoices are "ready to pay".
Data        : data/invoices.json, purchase_orders.json, goods_receipts.json, bank_statement.json, vendors.json

Run it      : python day3/labs/lab7_capstone.py --kit p1_invoice_recon
UI          : streamlit run day3/capstone/ui.py --server.port 8502

YOUR TODOs (Copilot prompts in day3/capstone/PROMPTS.md, section #1):
   TODO 1  find_duplicates(): same vendor + same total + different invoice number within 30 days
   TODO 2  needs_review(): ANY exception goes to the AP manager (today only "no PO" does)
   TODO 3  guard_check(): never call an invoice "ready to pay" if it has an exception
   BONUS   bonus_outputs(): after approval, draft the email to the vendor about the disputed invoice
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from langchain_core.tools import tool                       # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver       # noqa: E402
from langgraph.graph import END, START, StateGraph          # noqa: E402
from pydantic import BaseModel, Field                       # noqa: E402

from _shared.lc import chat_model                           # noqa: E402
from kitbase import (KitState, human_review, log, make_finalize, make_guardrail, make_refuse,  # noqa: E402
                     make_route_review, make_understand, make_work, route_scope)

HERE = Path(__file__).parent
KIT = {"no": 1, "title": "Invoice & Expense Reconciliation Agent", "user": "AP analyst, Meridian finance operations",
       "scope": "the November invoice batch (INV-2001 to INV-2006): matching, exceptions and payments",
       "samples": ["Reconcile invoice INV-2001.", "Reconcile INV-2002 and explain any problem.", "Check INV-2004.",
                   "Give me a summary of all exceptions in this batch.", "Draft the email to Bharat Chemicals about INV-2002."]}
D = {n: json.loads((HERE / "data" / f"{n}.json").read_text()) for n in
     ("invoices", "purchase_orders", "goods_receipts", "bank_statement", "vendors")}
INV = {i["invoice_id"]: i for i in D["invoices"]}
PO = {p["po_id"]: p for p in D["purchase_orders"]}
GRN = {g["po_id"]: g for g in D["goods_receipts"]}
PRICE_TOLERANCE = 0.02          # 2%


def _d(s):
    return date.fromisoformat(s)


# ─────────────────────────── the matching rules (plain Python, easy to test) ───────────────────────────
def match(inv_id: str) -> list[dict]:
    """Three-way match + bank check for one invoice. Returns a list of exceptions (empty = clean)."""
    i = INV.get(inv_id)
    if not i:
        return [{"invoice": inv_id, "type": "unknown_invoice", "detail": "not in the batch", "amount": 0}]
    ex = []
    po, grn = PO.get(i["po_id"]), GRN.get(i["po_id"])
    if not po:
        ex.append({"invoice": inv_id, "type": "no_po", "detail": "no purchase order on the invoice", "amount": i["total"]})
    else:
        if abs(i["unit_price"] - po["unit_price"]) / po["unit_price"] > PRICE_TOLERANCE:
            ex.append({"invoice": inv_id, "type": "price_mismatch", "amount": round((i["unit_price"] - po["unit_price"]) * i["qty"]),
                       "detail": f"invoice price {i['unit_price']:,.2f} vs PO price {po['unit_price']:,.2f} ({(i['unit_price'] / po['unit_price'] - 1) * 100:+.1f}%)"})
        if grn and i["qty"] != grn["qty_received"]:
            ex.append({"invoice": inv_id, "type": "qty_mismatch", "amount": round((i["qty"] - grn["qty_received"]) * i["unit_price"]),
                       "detail": f"billed {i['qty']} but received {grn['qty_received']} ({grn['grn_id']})"})
    paid = [b for b in D["bank_statement"] if b["ref"] == inv_id]
    if len(paid) > 1:
        ex.append({"invoice": inv_id, "type": "paid_twice", "amount": sum(b["amount"] for b in paid[1:]),
                   "detail": f"paid {len(paid)} times: " + ", ".join(f"{b['date']} {b['amount']:,}" for b in paid)})
    for dup in find_duplicates_of(inv_id):
        ex.append({"invoice": inv_id, "type": "duplicate", "amount": i["total"], "detail": f"looks like a duplicate of {dup}"})
    return ex


def find_duplicates_of(inv_id: str) -> list[str]:
    """✏️ TODO 1: return the ids of OTHER invoices with the same vendor and the same total, dated within
    30 days of this one, and dated EARLIER (so only the second copy is flagged). Use INV and _d()."""
    return []


# ─────────────────────────── tools ───────────────────────────
@tool
def get_invoice_bundle(invoice_id: str) -> str:
    """Everything about one invoice: the invoice, its purchase order, goods receipt and bank payments."""
    i = INV.get(invoice_id.strip().upper())
    if not i:
        return f"No invoice {invoice_id}."
    return json.dumps({"invoice": i, "purchase_order": PO.get(i["po_id"]), "goods_receipt": GRN.get(i["po_id"]),
                       "bank_payments": [b for b in D["bank_statement"] if b["ref"] == i["invoice_id"]]}) + f" [DOC:{i['invoice_id']}]"


@tool
def reconcile(invoice_id: str) -> str:
    """Run the three-way match, duplicate check and bank check for one invoice. Returns the exceptions found."""
    ex = match(invoice_id.strip().upper())
    return (json.dumps(ex) if ex else f"{invoice_id.upper()}: clean three-way match, no exceptions") + f" [MATCH:{invoice_id.upper()}]"


@tool
def batch_exceptions() -> str:
    """All exceptions in the whole invoice batch (INV-2001 to INV-2006)."""
    allx = [e for k in INV for e in match(k)]
    return json.dumps(allx) + " [MATCH:BATCH]"


TOOLS = [get_invoice_bundle, reconcile, batch_exceptions]


# ─────────────────────────── 1. understand ───────────────────────────
class Intent(BaseModel):
    in_scope: bool = Field(description="true only for requests about the invoice batch, purchase orders, goods receipts, payments or vendor follow-up")
    invoice_ids: list[str] = Field(default_factory=list, description="invoice ids like INV-2002")
    task: Literal["reconcile", "batch_summary", "vendor_email", "explain"] = Field(description="vendor_email = draft an email to a vendor")


understand = make_understand(Intent, "Classify an AP analyst's request about the November invoice batch (INV-2001 to INV-2006).")


# ─────────────────────────── 2. analyse ───────────────────────────
def analyse(s: KitState):
    ids = [i.strip().upper() for i in s["intent"].get("invoice_ids") or []] or list(INV)
    ex = [e for k in ids for e in match(k)]
    clean = [k for k in ids if not match(k)]
    return {"facts": {"invoices": ids, "exceptions": ex, "clean": clean},
            "audit": log("analyse", f"{len(ex)} exceptions, clean: {clean}")}


# ─────────────────────────── 3. work ───────────────────────────
WORK_PROMPT = """You are an AP reconciliation assistant at Meridian Retail Bank.
- The rules engine has already matched the invoices (facts). Do not invent exceptions; use the tools for details.
- For each invoice: say if it is clean or list each exception in plain words with the amount at risk and the
  evidence (PO, GRN, bank lines). Cite tags like [MATCH:INV-2002] or [DOC:INV-2002].
- Say "ready to pay" ONLY for clean invoices. For exceptions, say what the AP team should do next.
- At most 8 short lines or a small table."""
work = make_work(TOOLS, WORK_PROMPT)


# ─────────────────────────── 4. guardrail ───────────────────────────
def guard_check(answer: str, s: KitState) -> list[str]:
    """Return a list of problems (empty = OK).
    ✏️ TODO 3: for each exception in s["facts"]["exceptions"], if the answer says that invoice is
       "ready to pay" / "clear to pay" / "approved for payment" in the same sentence, flag it, e.g.
       ["INV-2004 has an exception but is called ready to pay"]. Tip: split the answer into sentences."""
    return []


guardrail = make_guardrail(guard_check)


# ─────────────────────────── 5. who must approve? ───────────────────────────
def needs_review(s: KitState) -> bool:
    """✏️ TODO 2: Meridian's AP policy: EVERY exception must be approved by the AP manager before payment
    or dispute. Today only 'no_po' goes to review. Change it to: any exception at all."""
    return any(e["type"] == "no_po" for e in (s.get("facts") or {}).get("exceptions", []))


def bonus_outputs(s: KitState) -> dict:
    """★ BONUS: when the task is "vendor_email" (and after the AP manager approved), write a short, polite
    email to the vendor (address in D["vendors"]) about the disputed invoice: what is wrong, the evidence,
    and what you need from them. Return {"email": {"to": ..., "subject": ..., "body": ...}}."""
    return {}


refuse = make_refuse(KIT["scope"])
finalize = make_finalize("AI-assisted reconciliation. Payments and disputes are released only by the AP team.", bonus_outputs)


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
