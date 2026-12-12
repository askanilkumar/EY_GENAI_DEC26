# EY GenAI Programme — Lab Guide

Everything runs on your lab desktop. No git, no setup — the files are already here.

## Each half-day
1. Open the Quest page from the desktop browser:
   - Day 1: `day1/day1_fn.html` · `day1/day1_an.html`
   - Day 2: `day2/day2_fn.html` · `day2/day2_an.html`
   - Day 3: `day3/day3_fn.html` · `day3/day3_an.html`
   (or the link the trainer shares in chat)
2. Pick your lab VM (e.g. hgenai07) at sign-in.
3. Do each level: widgets → checkpoint → lab. Labs run in **Terminal (Labs)**:
   ```bash
   python setup_check.py                                   # Level 0
   python day1/labs/lab1_llm_mechanics.py                  # basic → proof code
   python day1/labs/lab1_llm_mechanics.py --stretch        # stretch (edit the ★ section first)
   python day1/labs/lab5_case_study.py                     # case study
   ```
4. Paste each proof code into the Quest page.
5. Click **⬇ Progress** after every level. The trainer collects it from your lab automatically.

## Day 2
```bash
python day2/labs/lab0_day2_check.py          # Level 0
streamlit run day2/app.py                    # today's app (second terminal) → http://localhost:8501
python day2/labs/lab1_langchain.py           # Level 1 … lab5_case_study.py, lab6_mini_project.py
```
Mini project: `day2/mini_project/` (my_rag.py, my_golden.json, chat_app.py).

## Day 3
```bash
python day3/labs/lab0_day3_check.py          # Level 0
streamlit run day3/app.py                    # today's app (second terminal) → http://localhost:8501
python day3/labs/lab1_agent.py               # Level 1 … lab4_production.py
python day3/labs/lab7_capstone.py --kit p2   # capstone checker (p1, p2, p3, p9)
streamlit run day3/capstone/ui.py --server.port 8502   # capstone UI → http://localhost:8502
```
Capstone kits, prompt pack and blueprint: `day3/capstone/` (start with README.md and PROMPTS.md).

## Stuck?
| Problem | Fix |
|---|---|
| Joined late | `python setup_check.py` then `python catchup.py`; ask the trainer for a fast-track code |
| 429 / API error | wait 30 s and run again — labs retry and switch endpoints automatically |
| Proof code doesn't match | you picked the wrong VM at sign-in → ❓ Stuck? → Reset |
| Lost Quest progress | ❓ Stuck? → Restore → pick the file from Downloads |

Check what the trainer will collect: `python sync.py`
