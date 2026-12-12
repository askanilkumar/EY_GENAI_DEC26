from common import header, lab, tokens_box
import streamlit as st

header("3 · Complaint desk — a supervisor and specialist agents",
       "The supervisor reads the complaint, asks the right specialists one by one, then the writer sends ONE reply.",
       "Bank operations, IT support (L1 triage → network / DB / app teams), insurance claims (documents, fraud, payout).",
       "Each specialist is like a microservice with its own tools and permissions; the supervisor is the orchestrator.")
L3 = lab("lab3_multi_agent")
st.sidebar.markdown("**Team the supervisor knows**")
for k, v in L3.TEAM.items():
    st.sidebar.markdown(f"- **{k}** — {v}")
missing = [k for k in L3.SPECIALISTS if k not in L3.TEAM]
if missing:
    st.sidebar.warning(f"Built but not in TEAM: {missing}")
cs = {f"{c['id']} · {c['text'][:60]}…": c for c in L3.COMPLAINTS}
pick = st.selectbox("Complaint", list(cs) + ["(my own)"])
c = cs.get(pick) or {"id": "MY", "customer_id": st.text_input("Customer ID", "C104"),
                     "text": st.text_area("Complaint", "My ATM withdrawal failed and I also want to know the complaint timeline.")}
if st.button("▶ Send to the desk", type="primary"):
    out = L3.build_graph().invoke({"complaint": c["text"], "customer_id": c["customer_id"], "findings": [], "route_log": []},
                                  {"recursion_limit": 30})
    found = iter(out["findings"])
    for nxt, why in out["route_log"]:
        st.markdown(f"🧭 **supervisor → {nxt}** · _{why}_")
        f = next(found, None) if nxt != "FINISH" else None
        if f:
            st.info(f"**{nxt}** used {f['tools']}: {f['finding']}")
    st.success(f"✍️ **Reply to the customer:** {out['reply']}")
tokens_box()
