"""kitbase — the building blocks every capstone kit (and your own agent at work) re-uses.

The pattern (same for all 4 kits, and for the blueprint you take back):

    START → understand → (in scope?) ──no──▶ refuse ─────────────────────────────┐
                              │yes                                                ▼
                              ▼                                                  END
                           analyse   (rules + data, NO LLM: facts you can test)   ▲
                              ▼                                                   │
                            work     (an agent with tools writes the draft)       │
                              ▼                                                   │
                          guardrail  (domain check before anyone sees it)         │
                              ▼                                                   │
                     (needs a person?) ──yes──▶ human_review (interrupt) ──┐      │
                              │no                                          ▼      │
                              └──────────────────────────────────────▶ finalize ──┘

Java people: understand = request mapping/validation, analyse = service layer,
work = the AI part, guardrail = a filter/interceptor, human_review = an approval task
(like Camunda user task), finalize = the response DTO.
"""
from __future__ import annotations

import json
import operator
import re
import sys
from pathlib import Path
from typing import Annotated, TypedDict

CAP = Path(__file__).resolve().parent
ROOT = CAP.parents[1]
for p in (str(ROOT), str(ROOT / "day3")):
    if p not in sys.path:
        sys.path.insert(0, p)

from langchain.agents import create_agent          # noqa: E402
from langgraph.types import interrupt              # noqa: E402

from _shared.lc import chat_model, is_content_filtered   # noqa: E402
from agentkit.guards import looks_like_injection, mask_pii, unsafe_output  # noqa: E402

REFUSAL = "Sorry, I can only help with {scope}. Please ask a question about that."


class KitState(TypedDict, total=False):
    request: str                     # what the user typed
    intent: dict                     # output of understand (structured)
    facts: dict                      # output of analyse (rules + data)
    evidence: Annotated[list, operator.add]     # source lines with ids, for citations
    tools_used: Annotated[list, operator.add]
    draft: str                       # the agent's answer before the guardrail
    answer: str                      # what the user finally sees
    guard_flags: list
    route: str                       # refused | auto | human_review
    decision: dict                   # the person's decision, if asked
    extra: dict                      # bonus outputs (email, letter, table…)
    audit: Annotated[list, operator.add]


def log(node, did):
    return [{"node": node, "did": did}]


# ─────────────────────────── node factories ───────────────────────────
def make_understand(Intent, instructions):
    """LLM node → a validated Intent (pydantic). Intent must have `in_scope: bool`. Blocks injection first."""
    def understand(s: KitState):
        text = s["request"]
        if looks_like_injection(text):
            return {"intent": {"in_scope": False, "blocked": "prompt injection"}, "audit": log("understand", "blocked: prompt injection")}
        masked, pii = mask_pii(text)
        try:
            it = chat_model(max_tokens=200).with_structured_output(Intent).invoke(f"{instructions}\n\nRequest: {masked}")
            intent = it.model_dump()
        except Exception as e:
            if not is_content_filtered(e):
                raise
            intent = {"in_scope": False, "blocked": "azure content filter"}
        note = f"intent {json.dumps(intent, default=str)[:160]}" + (f" · masked {pii}" if pii else "")
        return {"intent": intent, "request": masked, "audit": log("understand", note)}
    return understand


def route_scope(s: KitState):
    return "analyse" if s["intent"].get("in_scope") else "refuse"


def make_refuse(scope):
    def refuse(s: KitState):
        return {"answer": REFUSAL.format(scope=scope), "route": "refused", "audit": log("refuse", "out of scope or blocked")}
    return refuse


def make_work(tools, prompt, max_steps=12):
    """The AI part: an agent with the kit's tools. It gets the request + the facts from analyse."""
    def work(s: KitState):
        agent = create_agent(chat_model(max_tokens=450), tools=tools, system_prompt=prompt)
        task = (f"Request: {s['request']}\n\nFacts already checked by the rules engine (trust these):\n"
                f"{json.dumps(s.get('facts', {}), indent=1, default=str)[:3500]}")
        out = agent.invoke({"messages": [{"role": "user", "content": task}]}, {"recursion_limit": max_steps})
        msgs = out["messages"]
        used = [m.name for m in msgs if m.type == "tool"]
        ev = [m.content[:400] for m in msgs if m.type == "tool"]
        return {"draft": msgs[-1].content, "tools_used": used, "evidence": ev,
                "audit": log("work", f"agent used tools {used or 'none'}")}
    return work


def make_guardrail(check):
    """check(answer, state) → list of problems. Common checks (PIN/OTP asks, promises) are added for free."""
    def guardrail(s: KitState):
        draft = s.get("draft", "")
        flags = list(unsafe_output(draft)) + list(check(draft, s) or [])
        ans = draft
        if flags:
            ans = draft + "\n\n⚠️ Held by guardrail: " + "; ".join(flags) + ". A reviewer must check this before it is used."
        return {"answer": ans, "guard_flags": flags, "audit": log("guardrail", f"flags {flags or 'none'}")}
    return guardrail


def make_route_review(needs_review):
    def route_review(s: KitState):
        return "human_review" if (s.get("guard_flags") or needs_review(s)) else "finalize"
    return route_review


def human_review(s: KitState):
    """HUMAN-IN-THE-LOOP: the graph pauses here. Resume with Command(resume={"approved": bool, "by": "...", "note": "..."})."""
    d = interrupt({"question": "Approve this output?", "request": s.get("request"), "answer": s.get("answer", "")[:600],
                   "flags": s.get("guard_flags", []), "facts": {k: v for k, v in (s.get("facts") or {}).items() if k != "rows"}})
    d = d if isinstance(d, dict) else {"approved": bool(d)}
    return {"decision": d, "route": "human_review",
            "audit": log("human_review", f"{'approved' if d.get('approved') else 'rejected'} by {d.get('by', 'reviewer')}")}


def make_finalize(disclaimer, extra_fn=None):
    def finalize(s: KitState):
        d = s.get("decision") or {}
        ans = s.get("answer") or s.get("draft", "")
        if d and not d.get("approved"):
            ans = f"❌ Rejected by {d.get('by', 'reviewer')}: {d.get('note', '')}\n\n(Draft kept for the audit trail.)\n\n" + ans
        elif d:
            ans = f"✅ Approved by {d.get('by', 'reviewer')}. {d.get('note', '')}\n\n" + ans
        out = {"answer": ans + f"\n\n— {disclaimer}", "route": s.get("route") or "auto", "audit": log("finalize", "done")}
        if extra_fn and (not d or d.get("approved")):
            ex = extra_fn(s) or {}
            if ex:
                out["extra"] = ex
                out["audit"] += log("bonus", f"extra outputs {list(ex)}")
        return out
    return finalize


# ─────────────────────────── helpers kits use ───────────────────────────
def numbers_in(text: str) -> list[float]:
    """All numbers in a text, e.g. '1,240.5 cr and 12%' → [1240.5, 12.0]. Years like 2026 are kept too."""
    out = []
    for m in re.findall(r"(?<![A-Za-z])\d[\d,]*\.?\d*", text or ""):
        try:
            out.append(float(m.replace(",", "").rstrip(".")))
        except ValueError:
            pass
    return out
