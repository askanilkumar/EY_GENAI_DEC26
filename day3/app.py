"""Day 3 app.  Start it once:   streamlit run day3/app.py     → open http://localhost:8501"""
from common import header, tokens_box
import streamlit as st

header("🏦 Meridian Agent Workbench · Day 3",
       "Agents · LangGraph · multi-agent · production guardrails — the same code as your labs, with buttons.",
       "Every page is a real job: an ops copilot with tools, a loan workflow with an approval gate, a complaint desk run by a team of agents, and a red-team test before go-live.",
       "LangChain4j has AiServices + @Tool for agents; LangGraph4j brings the same graph, checkpoint and interrupt ideas to Java.")

st.markdown("""
| Page | Lab | You can… |
|---|---|---|
| **1 Agent trace** | Lab 1 | ask the Ops Copilot anything and watch think → tool → observe → answer |
| **2 Loan triage (approval gate)** | Lab 2 | run a loan through the LangGraph workflow and approve / reject it yourself |
| **3 Complaint desk (multi-agent)** | Lab 3 | see the supervisor pick specialists and the writer combine their findings |
| **4 Guardrails red team** | Lab 4 | attack the copilot (injection, PII, big refunds) and read the trace and cost |

Capstone: a separate app → `streamlit run day3/capstone/ui.py --server.port 8502` → http://localhost:8502
""")
try:
    from _shared.llm import ENV_FILE
    st.success(f"Key file found: {ENV_FILE}") if ENV_FILE.exists() else st.error("No key file (~/labs/.env) — tell the trainer in chat.")
except SystemExit as e:
    st.error(str(e))
st.info("Tip: keep this terminal open. Run labs in a second terminal. After you edit a lab file, click “🔄 Reload my lab code” on its page.")
tokens_box()
