"""
Joined late? Run:   python catchup.py          (today's day is picked by date; or --day 2)

Runs the BASIC part of every Day-N lab you haven't passed yet, one after the
other (about 5–8 minutes in total), then syncs. Meanwhile, follow the live
session — you don't need to watch this terminal.

Then ask the trainer in chat for the fast-track code for the Quest page.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABS = {
    1: ["setup_check.py",
        "day1/labs/lab1_llm_mechanics.py",
        "day1/labs/lab2_structured_extraction.py",
        "day1/labs/lab3_prompt_guardrails.py",
        "day1/labs/lab4_semantic_search.py"],
    2: ["day2/labs/lab0_day2_check.py",
        "day2/labs/lab1_langchain.py",
        "day2/labs/lab2_vector_db.py",
        "day2/labs/lab3_rag.py",
        "day2/labs/lab4_rag_eval.py"],
    3: ["day3/labs/lab0_day3_check.py",
        "day3/labs/lab1_agent.py",
        "day3/labs/lab2_langgraph.py",
        "day3/labs/lab3_multi_agent.py",
        "day3/labs/lab4_production.py",
        "day3/labs/lab5_evals.py"],
}
DATES = {"2026-12-05": 1, "2026-12-06": 2, "2026-12-12": 3, "2026-12-13": 3}

ap = argparse.ArgumentParser()
ap.add_argument("--day", type=int)
from datetime import date  # noqa: E402
day = ap.parse_args().day or DATES.get(date.today().isoformat(), 1)
if day not in LABS:
    sys.exit(f"No catch-up list for Day {day} yet. Ask the trainer.")

print(f"\n=== Catch-up · Day {day} ===")
for i, script in enumerate(LABS[day]):
    lab = f"L{i}"
    result = ROOT / "submissions" / f"day{day}" / f"{lab}.json"
    if result.exists() and json.loads(result.read_text()).get("basic_pass"):
        print(f"  ✔ {lab} already passed — skipping")
        continue
    print(f"\n>>> Running {lab}: {script}")
    args = [sys.executable, str(ROOT / script)] + ([] if i == 0 else ["--express"])
    r = subprocess.run(args, cwd=ROOT)
    if r.returncode and i == 0:
        sys.exit("Setup is not working yet — fix Level 0 first (ask the trainer).")

subprocess.run([sys.executable, str(ROOT / "sync.py"), "--day", str(day)], cwd=ROOT)
print("\nDone. Paste the proof codes above into the Quest page (or use the fast-track code).")
