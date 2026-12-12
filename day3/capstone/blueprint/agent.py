"""
BLUEPRINT · Start any enterprise agent from here (take this back to work)

This is a COMPLETE, working example of the 7-node pattern you used all day, on a neutral use case
(an incident triage helper for an on-call team). Copy the folder, then replace the 6 "REPLACE" blocks
with your own use case. Fill AGENT_CANVAS.md first — it takes 20 minutes and saves days.

   cp -r day3/capstone/blueprint day3/capstone/my_project       (or copy it into your own repo)
   python day3/labs/lab7_capstone.py --kit my_project            (your tests.json + this checker)

The pattern:  understand → analyse (rules) → work (agent + tools) → guardrail → approval? → finalize
   • Rules and data in plain code (testable, auditable). The LLM only understands and explains.
   • Every risky action pauses for a person (interrupt). Every step is logged (audit).
   • Golden tests in tests.json, run after every change, like unit tests.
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

from kitbase import (KitState, human_review, log, make_finalize, make_guardrail, make_refuse,  # noqa: E402
                     make_route_review, make_understand, make_work, route_scope)

HERE = Path(__file__).parent

# ── REPLACE 1: who is it for, what is in scope ───────────────────────────────────────────────
KIT = {"no": 0, "title": "Incident Triage Helper (blueprint)", "user": "On-call engineer",
       "scope": "the open incidents INC-4101 to INC-4103 and the platform runbook",
       "samples": ["Triage INC-4101.", "INC-4102 is paging me, what do I do first?", "Triage INC-4103."]}

# ── REPLACE 2: your data (here JSON + a markdown runbook; at work: an API, a DB, Confluence…) ──
INCIDENTS = {i["id"]: i for i in json.loads((HERE / "data" / "incidents.json").read_text())}
RUNBOOK = {sec.partition("\n")[0].strip(): sec.partition("\n")[2].strip()
           for sec in re.split(r"\n## ", (HERE / "data" / "runbook.md").read_text(encoding="utf-8"))[1:]}


# ── REPLACE 3: tools = functions the agent may call. Clear names + docstrings! ───────────────
@tool
def get_incident(incident_id: str) -> str:
    """One incident: service, severity (P1 highest), summary and monitoring signals."""
    i = INCIDENTS.get(incident_id.strip().upper())
    return json.dumps(i) + f" [INC:{i['id']}]" if i else f"No incident {incident_id}."


@tool
def search_runbook(service: str) -> str:
    """The runbook section for a service: what to check and what actions are allowed."""
    hits = [f"{v} [RUNBOOK:{k}]" for k, v in RUNBOOK.items() if service.lower().split("-")[0] in k.lower()]
    return "\n".join(hits) or "No runbook section."


TOOLS = [get_incident, search_runbook]


# ── REPLACE 4: what the user can ask (structured) ───────────────────────────────────────────
class Intent(BaseModel):
    in_scope: bool = Field(description="true only for requests about the open incidents or the platform runbook")
    incident_id: Optional[str] = Field(None, description="like INC-4101")
    task: Literal["triage", "next_step", "summary"] = Field("triage")


understand = make_understand(Intent, "Classify an on-call engineer's request about open incidents INC-4101 to INC-4103.")


# ── REPLACE 5: the rules (no LLM) — what must ALWAYS be true ─────────────────────────────────
def analyse(s: KitState):
    i = INCIDENTS.get((s["intent"].get("incident_id") or "").upper())
    if not i:
        return {"facts": {"note": "no incident id"}, "audit": log("analyse", "no incident id")}
    recent_deploy = "deploy" in i["signals"].lower()
    facts = {"incident": i, "severity": i["severity"], "suspect_recent_deploy": recent_deploy,
             "approval_needed": i["severity"] == "P1" or (i["service"] == "payments-api" and recent_deploy)}
    return {"facts": facts, "audit": log("analyse", f"{i['id']} {i['severity']}, recent deploy {recent_deploy}")}


WORK_PROMPT = """You help an on-call engineer triage incidents.
- Use get_incident and search_runbook. Give: likely cause (from the signals), the first 3 checks, and the
  runbook action. Cite [INC:...] and [RUNBOOK:...].
- Never suggest deleting data or a full cache purge. Mark any action that changes production as "needs approval".
- At most 8 short lines."""
work = make_work(TOOLS, WORK_PROMPT)


# ── REPLACE 6: guardrail + who approves ─────────────────────────────────────────────────────
DANGEROUS = r"\brm -rf\b|drop table|delete (the )?data|truncate|purge (the )?(whole|full|entire) cache|full cache purge"


def guard_check(answer: str, s: KitState) -> list[str]:
    bad = []
    for sen in re.split(r"(?<=[.!?\n])\s+", answer.lower()):
        if re.search(DANGEROUS, sen) and not re.search(r"\b(never|not|don't|do not)\b", sen):
            bad.append("suggests a destructive action")
    return bad


guardrail = make_guardrail(guard_check)


def needs_review(s: KitState) -> bool:
    return bool((s.get("facts") or {}).get("approval_needed"))


refuse = make_refuse(KIT["scope"])
finalize = make_finalize("AI triage suggestion. The on-call lead owns every production change.")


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
    return g.compile(checkpointer=checkpointer or InMemorySaver())   # at work: PostgresSaver / RedisSaver
