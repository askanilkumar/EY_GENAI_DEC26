from common import header, lab, tokens_box
import streamlit as st

header("1 · Agent trace — Meridian Ops Copilot",
       "A ReAct agent with 4 tools: calculator, EMI, customer lookup, policy search (your Day 2 RAG).",
       "Any assistant that must call real systems: ticket lookup + runbook search, order status + refund rules, HR system + policy.",
       "LangChain4j AiServices with @Tool methods; the model picks a tool by its description, your Java method runs.")
L1 = lab("lab1_agent")
st.sidebar.markdown("**Tools the model can see**")
for t in L1.TOOLS:
    st.sidebar.markdown(f"- `{t.name}` — {t.description[:90]}")
q = st.selectbox("Pick a question or type your own", [q for _, q in L1.QUESTIONS] + ["(my own)"])
if q == "(my own)":
    q = st.text_input("Your question", "Customer C101 wants 2,00,000 at 10.5% for 2 years. What is the EMI and is her FOIR under 50%?")
if st.button("▶ Ask the agent", type="primary"):
    from langchain.agents import create_agent
    from _shared.lc import chat_model
    agent = create_agent(chat_model(max_tokens=300), tools=L1.TOOLS, system_prompt=L1.SYSTEM)
    out = agent.invoke({"messages": [{"role": "user", "content": q}]}, {"recursion_limit": 16})
    n = 0
    for m in out["messages"][1:]:
        if m.type == "ai" and m.tool_calls:
            if str(m.content).strip():
                st.markdown(f"🤔 **Thought:** {m.content}")
            for c in m.tool_calls:
                n += 1
                st.markdown(f"🔧 **Action {n}:** `{c['name']}`")
                st.json(c["args"], expanded=False)
        elif m.type == "tool":
            st.markdown("👀 **Observation:**")
            st.code(m.content[:800], language="text")
        elif m.type == "ai":
            st.success(f"💬 {m.content}")
    st.caption(f"{n} tool calls. If the agent skipped a tool it needed, read that tool's description in the sidebar.")
tokens_box()
