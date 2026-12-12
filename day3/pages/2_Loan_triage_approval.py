import time
from common import header, lab, tokens_box
import streamlit as st
from langgraph.types import Command

header("2 · Loan triage — LangGraph with a human approval gate",
       "extract → credit bureau → policy checks → (decline | approve | PAUSE for a loan officer) → rationale.",
       "Any workflow that needs a person's OK: payment release, access requests, production changes, refunds above a limit.",
       "Like a Camunda / Flowable process with a user task, but the steps can call an LLM. LangGraph4j exists for Java.")
L2 = lab("lab2_langgraph")
ss = st.session_state
if "loan_graph" not in ss or st.sidebar.button("New graph (clear memory)"):
    ss.loan_graph, ss.loan_thread, ss.loan_pause, ss.loan_log = L2.build_graph(), None, None, []
g = ss.loan_graph
apps = {a["id"]: a["text"] for a in L2.APPS}
pick = st.selectbox("Application", list(apps) + ["(paste my own)"])
text = st.text_area("RM note", apps.get(pick, "C106 Vikram Singh applies for a personal loan of Rs 4,00,000 for 3 years."), height=70)
officer = st.sidebar.text_input("You are the loan officer", "Loan officer")


def step(payload):
    cfg = {"configurable": {"thread_id": ss.loan_thread}}
    ss.loan_pause = None
    for chunk in g.stream(payload, cfg, stream_mode="updates"):
        for node, upd in chunk.items():
            if node == "__interrupt__":
                ss.loan_pause = upd[0].value
            else:
                ss.loan_log.append((node, {k: v for k, v in upd.items() if k != "audit"}))


if st.button("▶ Run the workflow", type="primary"):
    ss.loan_thread, ss.loan_log = f"{pick}-{int(time.time())}", []
    step({"application_id": ss.loan_thread, "application": text, "audit": []})
for node, upd in ss.get("loan_log", []):
    with st.expander(f"▶ {node}", expanded=False):
        st.json(upd, expanded=False)
if ss.get("loan_pause"):
    p = ss.loan_pause
    st.warning(f"⏸ **Paused at human_review.** {p['customer']} · {p['amount']} rupees · score {p['credit_score']} · FOIR {p['foir']}%")
    st.info(f"🤖 **AI risk reviewer (2nd agent) recommends:** {p.get('ai_recommendation', '')}")
    note = st.text_input("Note for the audit file", "")
    c1, c2 = st.columns(2)
    if c1.button("✅ Approve"):
        step(Command(resume={"approved": True, "by": officer, "note": note}))
        st.rerun()
    if c2.button("❌ Reject"):
        step(Command(resume={"approved": False, "by": officer, "note": note}))
        st.rerun()
if ss.get("loan_thread") and not ss.get("loan_pause"):
    cfg = {"configurable": {"thread_id": ss.loan_thread}}
    v = g.get_state(cfg).values
    if v.get("decision"):
        st.success(f"**{v['decision']}** by {v.get('decided_by')} · route {v.get('route')}")
        st.markdown(f"📝 {v.get('rationale', '')}")
        st.table(v.get("audit", []))
        hist = list(g.get_state_history(cfg))
        st.caption(f"💾 {len(hist)} checkpoints saved for thread {ss.loan_thread} — the run could pause for days and resume.")
tokens_box()
