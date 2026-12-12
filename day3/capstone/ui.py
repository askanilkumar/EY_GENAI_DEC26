"""Capstone UI — try your agent, approve or reject in the browser, see the audit trail.

    streamlit run day3/capstone/ui.py --server.port 8502      → open http://localhost:8502

It loads YOUR day3/capstone/<kit>/agent.py. After you change the code, click "🔄 Reload my agent".
"""
import json
import sys
import time
from pathlib import Path

CAP = Path(__file__).resolve().parent
sys.path.insert(0, str(CAP))

import streamlit as st                                    # noqa: E402
from harness import list_kits, load_kit                   # noqa: E402
from langgraph.types import Command                       # noqa: E402

st.set_page_config(page_title="Capstone agent", page_icon="🏦", layout="wide")
ss = st.session_state

kits = list_kits()
default = (CAP / "my_kit.txt").read_text().strip() if (CAP / "my_kit.txt").exists() else "p2_fin_statements"
kit = st.sidebar.selectbox("Your kit", kits, index=kits.index(default) if default in kits else 0)
if st.sidebar.button("🔄 Reload my agent (after a code change)") or ss.get("kit") != kit:
    ss.mod, _ = load_kit(kit)
    ss.graph = ss.mod.build_graph()
    ss.kit, ss.pending, ss.final, ss.steps, ss.thread = kit, None, None, [], None
mod, graph = ss.mod, ss.graph
K = getattr(mod, "KIT", {})
reviewer = st.sidebar.text_input("Your name (reviewer)", "Reviewer")
st.sidebar.caption("Every run is saved by the checkpointer with its own thread ID, and every node writes to the audit trail.")
with st.sidebar.expander("🗺️ Graph (Mermaid)"):
    try:
        st.code(graph.get_graph().draw_mermaid(), language="text")
        st.caption("Paste into https://mermaid.live to see the picture.")
    except Exception as e:
        st.write(e)

st.title(f"🏦 Capstone #{K.get('no', '?')} · {K.get('title', kit)}")
st.caption(f"User: {K.get('user', '-')} · Scope: {K.get('scope', '-')}")

samples = K.get("samples", [])
pick = st.selectbox("Try a sample request (or type your own below)", ["—"] + samples, key="sample")
text = st.text_area("Request", "" if pick == "—" else pick, height=80)


def advance(payload):
    cfg = {"configurable": {"thread_id": ss.thread}}
    paused = None
    with st.status("Running the graph…", expanded=True) as box:
        for chunk in graph.stream(payload, cfg, stream_mode="updates"):
            for node, upd in chunk.items():
                if node == "__interrupt__":
                    paused = upd[0].value
                    st.write("⏸ **paused for human approval**")
                else:
                    ss.steps.append(node)
                    st.write(f"▶ **{node}**")
        box.update(label="Paused — waiting for your approval" if paused else "Done", state="complete")
    ss.pending = paused
    ss.final = None if paused else graph.get_state(cfg).values


if st.button("▶ Run", type="primary", disabled=not text.strip(), key="run"):
    ss.thread, ss.steps = f"ui-{int(time.time() * 1000)}", []
    try:
        advance({"request": text, "audit": [], "evidence": [], "tools_used": []})
    except SystemExit as e:
        st.error(str(e))
    except Exception as e:
        st.error(f"{type(e).__name__}: {e}")

if ss.get("pending"):
    p = ss.pending
    st.warning("👩‍💼 **Human approval needed** — you are the reviewer.")
    c1, c2 = st.columns([3, 2])
    c1.markdown("**Draft answer**")
    c1.markdown(p.get("answer", ""))
    if p.get("flags"):
        c1.error("Guardrail flags: " + "; ".join(p["flags"]))
    c2.markdown("**Facts from the rules engine**")
    c2.json(p.get("facts", {}), expanded=False)
    note = st.text_input("Note for the audit trail", "")
    a, b = st.columns(2)
    if a.button("✅ Approve", key="approve"):
        advance(Command(resume={"approved": True, "by": reviewer, "note": note}))
        st.rerun()
    if b.button("❌ Reject", key="reject"):
        advance(Command(resume={"approved": False, "by": reviewer, "note": note or "rejected in UI"}))
        st.rerun()

f = ss.get("final")
if f:
    st.subheader("Answer")
    st.markdown(f.get("answer", ""))
    for k, v in (f.get("extra") or {}).items():
        st.subheader(f"★ {k}")
        st.markdown(v if isinstance(v, str) else "```json\n" + json.dumps(v, indent=1, ensure_ascii=False) + "\n```")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Route", f.get("route", "-"))
    m2.metric("Tools used", len(f.get("tools_used") or []))
    m3.metric("Guardrail flags", len(f.get("guard_flags") or []))
    m4.metric("Audit steps", len(f.get("audit") or []))
    if f.get("route_log"):
        with st.expander("👥 The agent team: who worked, and why", expanded=True):
            found = iter(f.get("findings") or [])
            for nxt, why in f["route_log"]:
                st.markdown(f"🧭 **supervisor → {nxt}** · _{why}_")
                fd = next(found, None) if nxt != "FINISH" else None
                if fd:
                    st.info(f"**{fd['agent']}** used {fd['tools']}: {fd['finding']}")
    with st.expander("🧾 Audit trail"):
        st.table(f.get("audit") or [])
    with st.expander("🔧 Tools and evidence"):
        st.write(f.get("tools_used"))
        for e in f.get("evidence") or []:
            st.code(e, language="text")
    with st.expander("📐 Intent and facts"):
        st.json({"intent": f.get("intent"), "facts": f.get("facts")}, expanded=False)
