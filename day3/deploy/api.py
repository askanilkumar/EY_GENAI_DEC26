"""Meridian Financial Statement Analyzer — the capstone #2 team of agents as a web API.

Same code on your VM and on Kubernetes:
    local:  python -m uvicorn --app-dir day3/deploy api:app --port 8600
    AKS:    the Docker image runs the same command (see Dockerfile, k8s.yaml)

    GET  /health                      → {"status": "ok", "env": "aks", "pod": "...", "version": "v1"}
    POST /analyze  {"question", "user"} → done (answer) OR needs_approval (thread_id + draft)
    POST /approve  {"thread_id", "approved", "by", "note"} → resumes the paused run → final answer
"""
import os
import socket
import sys
import time
import uuid
from pathlib import Path

DAY3 = Path(__file__).resolve().parents[1]
for p in (str(DAY3.parent), str(DAY3), str(DAY3 / "capstone")):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import FastAPI, HTTPException            # noqa: E402
from langgraph.types import Command                    # noqa: E402
from pydantic import BaseModel                         # noqa: E402

from agentkit.obs import lf_config, lf_flush           # noqa: E402
from agentkit.runner import run_graph                  # noqa: E402
from harness import load_kit                           # noqa: E402

ENV, POD, VERSION = os.getenv("DEPLOY_ENV", "local"), socket.gethostname(), os.getenv("APP_VERSION", "v1")
MOD, _ = load_kit("p2_fin_statements")
# Production policy, owned by the platform team: red-flag reports always need a senior analyst.
# (In your capstone you put this same rule inside needs_review() — TODO 2.)
_kit_rule = MOD.needs_review
MOD.needs_review = lambda s: _kit_rule(s) or s.get("intent", {}).get("task") == "red_flags"
GRAPH = MOD.build_graph()            # InMemorySaver: fine with sticky sessions; in real prod use PostgresSaver
app = FastAPI(title="Meridian Financial Statement Analyzer", version=VERSION)


class AskIn(BaseModel):
    question: str
    user: str = "anonymous"


class DecisionIn(BaseModel):
    thread_id: str
    approved: bool
    by: str = "reviewer"
    note: str = ""


def _reply(final, pauses, tid, t0):
    base = {"thread_id": tid, "pod": POD, "env": ENV, "version": VERSION, "ms": int((time.perf_counter() - t0) * 1000)}
    if pauses and not final.get("decision"):
        return {"status": "needs_approval", "draft": pauses[-1].get("answer", ""), "flags": pauses[-1].get("flags", []), **base}
    return {"status": "done", "answer": final.get("answer", ""), "route": final.get("route"),
            "tools": final.get("tools_used", []), "agents": [f["agent"] for f in final.get("findings", [])], **base}


@app.get("/health")
def health():
    return {"status": "ok", "env": ENV, "pod": POD, "version": VERSION}


@app.post("/analyze")
def analyze(body: AskIn):
    t0, tid = time.perf_counter(), uuid.uuid4().hex[:12]
    cfg, _ = lf_config(user=body.user, session=f"api-{ENV}", tags=["api", ENV, VERSION], name="analyze")
    final, pauses = run_graph(GRAPH, {"request": body.question, "audit": [], "evidence": [], "tools_used": []},
                              thread_id=tid, decide=None, show=False, config_extra=cfg)
    lf_flush()
    return _reply(final, pauses, tid, t0)


@app.post("/approve")
def approve(body: DecisionIn):
    t0 = time.perf_counter()
    state = GRAPH.get_state({"configurable": {"thread_id": body.thread_id}})
    if not state.next:
        raise HTTPException(404, f"No paused run {body.thread_id} on pod {POD} (sticky session lost? In prod: PostgresSaver).")
    final, pauses = run_graph(GRAPH, Command(resume={"approved": body.approved, "by": body.by, "note": body.note}),
                              thread_id=body.thread_id, decide=None, show=False)
    return _reply(final, pauses, body.thread_id, t0)
