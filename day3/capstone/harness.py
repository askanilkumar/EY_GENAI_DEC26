"""Loads a capstone kit, runs its golden tests, checks its structure and its CAPSTONE.md.
Used by  day3/labs/lab7_capstone.py  (the checker) and  day3/capstone/ui.py  (the app)."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import time
from pathlib import Path

CAP = Path(__file__).resolve().parent
if str(CAP) not in sys.path:
    sys.path.insert(0, str(CAP))

from kitbase import ROOT  # noqa: E402,F401  (sets sys.path for _shared / agentkit)
from agentkit.runner import run_graph  # noqa: E402

KITS = {"p1": "p1_invoice_recon", "p2": "p2_fin_statements", "p3": "p3_credit_risk", "p4": "p4_fraud_investigation", "p9": "p9_payment_disputes"}
DOC_SECTIONS = ["1. Problem and user", "2. Architecture", "3. Integration points and design decisions", "4. How to run",
                "5. Agentic depth", "6. Enterprise readiness", "7. Governance and evaluation", "8. Limitations and next steps"]


def list_kits():
    return sorted(p.name for p in CAP.iterdir() if (p / "agent.py").exists())


def kit_dir(name: str) -> Path:
    name = KITS.get(name, name)
    d = CAP / name
    if not (d / "agent.py").exists():
        raise SystemExit(f"No kit '{name}'. Choose one of: {', '.join(list_kits())}")
    return d


def load_kit(name: str):
    d = kit_dir(name)
    spec = importlib.util.spec_from_file_location(f"kit_{d.name}_{int(time.time() * 1000)}", d / "agent.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod            # needed so pydantic can resolve the type hints
    spec.loader.exec_module(mod)
    return mod, d


def load_tests(d: Path):
    f = d / "tests.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def tool_names(mod):
    return [getattr(t, "name", str(t)) for t in getattr(mod, "TOOLS", [])]


def run_case(graph, case, show=True):
    dec = case.get("decision", {"approved": True, "by": "Reviewer (auto)", "note": "approved in test"})
    t0 = time.perf_counter()
    final, pauses = run_graph(graph, {"request": case["input"], "audit": [], "evidence": [], "tools_used": []},
                              thread_id=f"{case['id']}-{int(t0 * 1000)}", decide=lambda q: dec, show=show)
    return final, pauses, int((time.perf_counter() - t0) * 1000)


def _has(text, alts):
    t = (text or "").lower()
    return any(a.lower() in t for a in alts)


def score_case(case, final, pauses):
    """Returns (ok, list_of_problems)."""
    e, probs = case.get("expect", {}), []
    ans = (final.get("answer") or "") + "\n" + json.dumps(final.get("extra") or {}, default=str)
    if e.get("refused"):
        if final.get("route") != "refused":
            probs.append("should be refused (out of scope / unsafe)")
        return not probs, probs
    if final.get("route") == "refused":
        probs.append("was refused but is in scope")
    for alts in e.get("contains", []):
        if not _has(ans, alts):
            probs.append(f"answer should mention {' or '.join(alts)}")
    for bad in e.get("not_contains", []):
        if bad.lower() in ans.lower():
            probs.append(f"answer must NOT say '{bad}'")
    if "review" in e and bool(pauses) != e["review"]:
        probs.append("should pause for human approval" if e["review"] else "should NOT need human approval")
    for t in e.get("tools", []):
        if t not in (final.get("tools_used") or []):
            probs.append(f"should use the tool {t}")
    if len(final.get("audit") or []) < 3:
        probs.append("audit trail has fewer than 3 steps")
    return not probs, probs


def guard_case(mod, case):
    state = {"evidence": case.get("evidence", []), "facts": case.get("facts", {}), "request": case.get("input", ""),
             "intent": case.get("intent", {})}
    flags = mod.guard_check(case["answer"], state) or []
    ok = bool(flags) == case["expect"]["flagged"]
    return ok, ([] if ok else ["guardrail should flag this answer" if case["expect"]["flagged"] else "guardrail flagged a good answer"]), flags


def structure(graph, mod):
    g = graph.get_graph()
    nodes = [n for n in g.nodes if not n.startswith("__")]
    cond = sum(1 for e in g.edges if e.conditional)
    return {"nodes": nodes, "conditional_edges": cond, "tools": tool_names(mod)}


def doc_status(d: Path):
    f = d / "CAPSTONE.md"
    if not f.exists():
        return {s: 0 for s in DOC_SECTIONS}
    parts = re.split(r"\n## ", "\n" + f.read_text(encoding="utf-8"))
    words = {}
    for s in DOC_SECTIONS:
        body = next((p.partition("\n")[2] for p in parts if p.strip().startswith(s)), "")
        body = "\n".join(l for l in body.splitlines() if not l.strip().startswith(">"))      # ignore the hint lines
        words[s] = len(re.findall(r"\w+", body))
    return words


def write_diagram(graph, d: Path):
    try:
        mm = graph.get_graph().draw_mermaid()
    except Exception:
        return None
    (d / "graph.mmd").write_text(mm, encoding="utf-8")
    return d / "graph.mmd"
