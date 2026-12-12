"""
DAY 3 · LEVEL 0 — Day 3 check.   Run:  python day3/labs/lab0_day3_check.py

Checks today's tools (LangGraph, LangChain agents) and makes one tiny LangGraph run.
Gives your Level 0 code. About 1 minute.
"""
import importlib.metadata as md
import importlib.util
import operator
import sys
from pathlib import Path
from typing import Annotated, TypedDict

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from _shared.progress import load_student, save_result  # noqa: E402

print("\n=== DAY 3 · LEVEL 0 · Day 3 check ===\n")
checks = {}
cfg = load_student()
print(f"  ✅ You are {cfg['student_name']}  ·  lab ID {cfg['student_id']}")

need = {"langgraph": "langgraph", "langchain": "langchain", "langchain_openai": "langchain-openai",
        "chromadb": "chromadb", "streamlit": "streamlit"}
missing = []
for mod, pkg in need.items():
    try:
        __import__(mod)
        print(f"  ✅ {pkg:<17} {md.version(pkg)}")
    except Exception:
        missing.append(pkg)
        print(f"  ❌ {pkg:<17} missing — run:  pip install {pkg}")
checks["Day 3 packages installed"] = not missing

# After lunch (Level 5 evals, Level 6 deploy) we also need these. Install them now if missing (about 30 s).
extra = [p for p in ("langfuse", "fastapi", "uvicorn") if importlib.util.find_spec(p) is None]
if extra:
    import subprocess
    print(f"  ⏳ installing {extra} for the afternoon labs …")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", *extra], check=False)
    importlib.invalidate_caches()
    extra = [p for p in extra if importlib.util.find_spec(p) is None]
print(f"  {'✅' if not extra else '⚠️'} afternoon packages (langfuse, fastapi, uvicorn): {'ready' if not extra else 'missing ' + str(extra) + ' — tell the trainer'}")

graph_ok = False
if not missing:
    from langgraph.graph import StateGraph, START, END
    from langgraph.checkpoint.memory import InMemorySaver
    from _shared.lc import chat_model

    # The smallest useful LangGraph: a STATE (a dict), 2 NODES (functions), EDGES (arrows).
    class State(TypedDict):
        question: str
        answer: str
        steps: Annotated[list, operator.add]     # each node ADDS to this list (a "reducer")

    def ask_model(s: State):
        return {"answer": chat_model(max_tokens=5).invoke(f"Reply with exactly: {s['question']}").content,
                "steps": ["ask_model"]}

    def check(s: State):
        return {"steps": ["check"]}

    g = StateGraph(State)
    g.add_node("ask_model", ask_model)
    g.add_node("check", check)
    g.add_edge(START, "ask_model")
    g.add_edge("ask_model", "check")
    g.add_edge("check", END)
    graph = g.compile(checkpointer=InMemorySaver())
    try:
        out = graph.invoke({"question": "READY", "steps": []}, {"configurable": {"thread_id": "check-1"}})
        graph_ok = "READY" in out["answer"].upper() and out["steps"] == ["ask_model", "check"]
        print(f"  {'✅' if graph_ok else '❌'} LangGraph ran: START → {' → '.join(out['steps'])} → END · model said {out['answer']!r}")
    except SystemExit as e:
        print(f"  ❌ Model call failed. {e}")
    except Exception as e:
        print(f"  ❌ LangGraph run failed: {type(e).__name__}: {str(e)[:150]}")
checks["A tiny LangGraph runs with the course model"] = graph_ok

print("\n  👉 Now start today's app in a SECOND terminal (keep it open all day):")
print("       streamlit run day3/app.py")
print("     Then open  http://localhost:8501  in Chrome on your lab desktop.")
save_result(3, "L0", "Day 3 check", all(checks.values()), False, checks)
