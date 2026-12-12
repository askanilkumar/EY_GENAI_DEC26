"""
DAY 3 · LAB 6 · Deploy — "The 3-agent analyzer as a web API: on your VM, then on Kubernetes"

The use case
  The credit team wants the Financial Statement Analyzer inside their loan system, so it must be
  a SERVICE: an HTTP API that any app (Java, .NET, a portal) can call. Same code everywhere:
     1. you run the API on your VM (uvicorn, port 8600)
     2. the trainer runs the SAME code as a Docker image on Azure Kubernetes Service (2 pods)
     3. you call both, including the human approval step over HTTP (approve with a POST)
  Every call is traced in Langfuse with the tag local or aks.

  BASIC   python day3/labs/lab6_deploy.py            (~2 min)
  EXTRA   python day3/labs/lab6_deploy.py --stretch  (a small load test on Kubernetes)

  The deployment files: day3/deploy/api.py, Dockerfile, k8s.yaml (read them — they are short).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from _shared.progress import load_student, save_result     # noqa: E402

LOCAL = "http://localhost:8600"

# ✏️ YOUR TURN (basic): paste the Kubernetes URL the trainer shares in chat, like "http://20.193.10.42"
AKS_URL = ""


def call(base, path, body=None, timeout=180):
    req = urllib.request.Request(base.rstrip("/") + path, method="POST" if body is not None else "GET",
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read())
    out["_client_ms"] = int((time.perf_counter() - t0) * 1000)
    return out


def start_local():
    try:
        return call(LOCAL, "/health", timeout=3), None
    except Exception:
        pass
    try:
        import fastapi, uvicorn  # noqa: F401,E401
    except ImportError:
        sys.exit("   Missing packages. Run:  pip install fastapi uvicorn langfuse   then run this lab again.")
    log = open(Path(__file__).parent / ".runs_api.log", "w")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "--app-dir", "day3/deploy", "api:app", "--port", "8600"],
                            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "DEPLOY_ENV": "local"})
    for _ in range(40):
        time.sleep(0.5)
        try:
            return call(LOCAL, "/health", timeout=2), proc
        except Exception:
            if proc.poll() is not None:
                break
    sys.exit("   The local API did not start. Look at day3/labs/.runs_api.log")


def show(tag, r):
    if r.get("status") == "needs_approval":
        print(f"   {tag} ⏸ needs_approval · thread {r['thread_id']} · pod {r['pod']} · {r['_client_ms']} ms")
        print(f"        draft → {' '.join(r.get('draft', '').split())[:200]}")
    else:
        print(f"   {tag} ✅ {r.get('status')} · agents {r.get('agents')} · tools {r.get('tools')} · pod {r.get('pod')} · {r['_client_ms']} ms")
        print(f"        answer → {' '.join(r.get('answer', '').split())[:220]}")


def basic(express=False):
    user = load_student().get("student_id", "unknown")
    print("\nT1 · Start the API on YOUR VM (same code as the Docker image)")
    h, proc = start_local()
    print(f"   {LOCAL}/health → {h}")
    print(f"   💡 Open {LOCAL}/docs in Chrome: FastAPI draws a page where you can try every endpoint.")
    res = {"local_health": h.get("status") == "ok"}
    try:
        print("\nT2 · Ask the 3-agent analyzer over HTTP (POST /analyze)")
        r = call(LOCAL, "/analyze", {"question": "What was Kaveri Textiles' revenue in FY26?", "user": user})
        show("local", r)
        res["local_answer"] = r.get("status") in ("done", "needs_approval")

        print("\nT3 · Human approval over HTTP: the run PAUSES, a reviewer approves with a POST, it resumes")
        r = call(LOCAL, "/analyze", {"question": "Prepare a red-flag summary on Kaveri Textiles for FY26.", "user": user})
        show("local", r)
        if r.get("status") == "needs_approval":
            print(f"   👩‍💼 POST /approve {{thread_id: {r['thread_id']}, approved: true}}  ← what the loan system's 'Approve' button sends")
            r2 = call(LOCAL, "/approve", {"thread_id": r["thread_id"], "approved": True, "by": f"{user} (senior analyst)"})
            show("local", r2)
            res["approval_over_http"] = r2.get("status") == "done" and "Approved" in r2.get("answer", "")
        else:
            res["approval_over_http"] = False

        print("\nT4 · The SAME code on Kubernetes (2 pods behind a load balancer)")
        if not AKS_URL:
            print("   AKS_URL is empty: paste the URL from the trainer’s chat message into lab6_deploy.py.")
            res["aks"] = False
        else:
            try:
                ah = call(AKS_URL, "/health", timeout=10)
                print(f"   {AKS_URL}/health → {ah}")
                r = call(AKS_URL, "/analyze", {"question": "What was Kaveri Textiles' revenue in FY26?", "user": user})
                show("aks  ", r)
                res["aks"] = ah.get("env") == "aks" and r.get("status") in ("done", "needs_approval")
                print("   ➜ Same answer, same agents — now on a cluster. Langfuse shows this call with the tag 'aks'.")
            except Exception as e:
                print(f"   ❌ could not reach {AKS_URL}: {type(e).__name__}: {str(e)[:100]} (check the URL; ask the trainer)")
                res["aks"] = False
    finally:
        if proc:
            proc.terminate()
    checks = {"✏️ AKS_URL set and the Kubernetes API answered": express or res.get("aks", False),
              "API runs on your VM (/health)": res["local_health"],
              "POST /analyze answered with the 3-agent team": res.get("local_answer", False),
              "Approval over HTTP: paused, approved with POST /approve, finished": res.get("approval_over_http", False)}
    return all(checks.values()), checks, {"aks_url_set": bool(AKS_URL)}


def stretch():
    user = load_student().get("student_id", "unknown")
    print("\n★ EXTRA CHALLENGE · a small load test on Kubernetes (8 questions at the same time)")
    if not AKS_URL:
        print("   Set AKS_URL first (basic lab).")
        return False, {"AKS_URL set": False}, {}
    qs = ["What was Kaveri Textiles' revenue in FY26?", "What is Sahyadri Foods' current ratio for FY26?",
          "How has Kaveri's revenue changed from FY24 to FY26?", "What is Kaveri's debt to equity ratio in FY26?"] * 2

    def one(q):
        try:
            return call(AKS_URL, "/analyze", {"question": q, "user": f"{user}-load"})
        except Exception as e:
            return {"error": str(e)[:80], "_client_ms": 0}
    t0 = time.perf_counter()
    with ThreadPoolExecutor(8) as ex:
        out = list(ex.map(one, qs))
    wall = time.perf_counter() - t0
    ok = [o for o in out if "error" not in o]
    ms = sorted(o["_client_ms"] for o in ok) or [0]
    pods = sorted({o.get("pod") for o in ok})
    print(f"   {len(ok)}/{len(qs)} OK in {wall:.1f} s · fastest {ms[0]} ms · slowest {ms[-1]} ms · pods used {pods}")
    print("   ➜ All on one pod? That is the sticky session (sessionAffinity: ClientIP) — your VM is one client IP.")
    print("     Real production: PostgresSaver for the checkpoints, then remove stickiness and let the pods share the load.")
    checks = {"8 parallel calls, no errors": len(ok) == len(qs), "Slowest call under 60 seconds": ms[-1] < 60000}
    return all(checks.values()), checks, {"slowest_ms": ms[-1], "pods": pods}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stretch", action="store_true")
    ap.add_argument("--express", action="store_true")
    a = ap.parse_args()
    if a.stretch:
        ok, checks, details = stretch()
        save_result(3, "L6", "Deploy to Kubernetes", False, ok, checks, details)
    else:
        ok, checks, details = basic(a.express)
        save_result(3, "L6", "Deploy to Kubernetes", ok, False, checks, details, express=a.express)
