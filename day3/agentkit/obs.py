"""Langfuse in 4 small functions (observability + eval scores). Works WITHOUT Langfuse too.

    cfg, trace_id = lf_config(user="hgenai07", session="lab5", tags=["eval", "v1"], name="p2-eval")
    graph.invoke(inputs, {**cfg, "configurable": {"thread_id": "t1"}})     # every LLM/tool call → one Langfuse trace
    lf_score(trace_id, "correct", 1, comment="mentions 1,240")             # attach an eval score to that trace
    lf_flush()                                                              # send everything before the script ends

Keys come from ~/labs/.env (the trainer adds them): LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_HOST.
No keys or no package → everything still runs; nothing is sent; lf_on() is False.
"""
from __future__ import annotations

import os

_client = None


def lf_on() -> bool:
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        return False
    try:
        import langfuse  # noqa: F401
        return True
    except Exception:
        return False


def _lf():
    global _client
    if _client is None:
        from langfuse import get_client
        _client = get_client()
    return _client


def lf_config(user: str, session: str, tags: list[str], name: str):
    """Returns (LangChain config dict, trace_id or None). Merge the config into your invoke() config."""
    if not lf_on():
        return {}, None
    try:
        from langfuse.langchain import CallbackHandler
        tid = _lf().create_trace_id()
        handler = CallbackHandler(trace_context={"trace_id": tid})
        return {"callbacks": [handler], "run_name": name,
                "metadata": {"langfuse_user_id": user, "langfuse_session_id": session, "langfuse_tags": tags}}, tid
    except Exception as e:                                   # never break a lab because of tracing
        print(f"   (Langfuse off: {type(e).__name__}: {str(e)[:80]})")
        return {}, None


def lf_score(trace_id, name: str, value, comment: str = ""):
    if not trace_id:
        return False
    try:
        dt = "BOOLEAN" if isinstance(value, bool) else "NUMERIC"
        _lf().create_score(trace_id=trace_id, name=name, value=float(value), data_type=dt, comment=comment[:500])
        return True
    except Exception:
        return False


def lf_url(trace_id):
    try:
        return _lf().get_trace_url(trace_id=trace_id) if trace_id else None
    except Exception:
        return None


def lf_flush():
    if _client is not None:
        try:
            _client.flush()
        except Exception:
            pass
