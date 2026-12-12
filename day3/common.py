"""Shared bits for the Day 3 Streamlit app pages."""
import importlib
import sys
from pathlib import Path

DAY3 = Path(__file__).resolve().parent
ROOT = DAY3.parent
for p in (str(ROOT), str(DAY3), str(DAY3 / "labs")):
    if p not in sys.path:
        sys.path.insert(0, p)

import streamlit as st  # noqa: E402


def header(title, use_case, at_work, java):
    st.set_page_config(page_title=title, page_icon="🏦", layout="wide")
    st.title(title)
    st.caption(use_case)
    with st.expander("💼 Where would I use this at work?  ·  ☕ Java equivalent"):
        st.markdown(at_work)
        st.markdown(f"**Java:** {java}")


def lab(name):
    """Import YOUR lab file (so your edits show here). The sidebar button reloads it after you change it."""
    mod = importlib.import_module(name)
    if st.sidebar.button("🔄 Reload my lab code", key=f"reload_{name}"):
        mod = importlib.reload(mod)
        st.cache_resource.clear()
    return mod


def tokens_box():
    from _shared.llm import METER, usd_cost
    st.sidebar.caption(f"This session: {METER['calls']} calls · {METER['prompt_tokens'] + METER['completion_tokens']} chat tokens · ≈ ${usd_cost():.4f}")
