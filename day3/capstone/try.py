"""Try capstone #2 (the 3-agent Financial Statement Analyzer) with ONE question — practice from any level.

    python day3/capstone/try.py "What is Kaveri's current ratio in FY26?"
    python day3/capstone/try.py "Prepare a red-flag summary on Kaveri Textiles for FY26."     (pauses for YOUR approval)
    python day3/capstone/try.py --kit p1 "Check INV-2004."                                     (another kit)

Shows: the intent, the supervisor's choices, each analyst's tools and findings, the guardrail, the approval
pause, and the final answer. Nothing is saved and no code is given — it is for practice.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import load_kit           # noqa: E402
from agentkit.trace import short       # noqa: E402
from langgraph.types import Command    # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("question")
ap.add_argument("--kit", default="p2")
a = ap.parse_args()
mod, _ = load_kit(a.kit)
graph = mod.build_graph()
cfg = {"configurable": {"thread_id": "try"}}
payload = {"request": a.question, "audit": [], "evidence": [], "tools_used": []}
print(f"\n❓ {a.question}\n")
while True:
    paused = None
    for chunk in graph.stream(payload, cfg, stream_mode="updates"):
        for node, up in chunk.items():
            if node == "__interrupt__":
                paused = up[0].value
                continue
            if node == "understand":
                print(f"  🎯 understand  → {json.dumps(up.get('intent'), default=str)[:150]}")
            elif node == "analyse":
                print(f"  📐 analyse     → rules engine facts: {short(up.get('facts'), 150)}")
            elif node == "supervisor":
                for nxt, why in up.get("route_log", []):
                    print(f"  🧭 supervisor  → {nxt}  ({why})")
            elif up.get("findings"):
                f = up["findings"][0]
                print(f"  {'📊' if node == 'numbers' else '📄'} {node:<11} → tools {f['tools']}\n       {short(f['finding'], 260)}")
            elif node == "work":
                print(f"  🤖 work        → tools {up.get('tools_used')}")
            elif node == "writer":
                print("  ✍️ writer      → combined the findings")
            elif node == "guardrail":
                print(f"  🛡️ guardrail   → {up.get('guard_flags') or 'no problems'}")
            elif node == "refuse":
                print("  🚫 refused (out of scope or unsafe)")
    if not paused:
        break
    print(f"\n  ⏸  APPROVAL NEEDED. Draft:\n     {short(paused.get('answer', ''), 500)}")
    yes = (input("\n  👩‍💼 Approve? type y or n, then Enter: ").strip().lower() if sys.stdin.isatty() else "y").startswith("y")
    payload = Command(resume={"approved": yes, "by": "You (practice)", "note": "decided in try.py"})
final = graph.get_state(cfg).values
print(f"\n💬 ANSWER\n{final.get('answer', '')}\n")
