"""Langfuse in 4 small functions (observability + eval scores). Works WITHOUT Langfuse too.

    cfg, trace_id = lf_config(user="hgenai07", session="lab5", tags=["eval", "v1"], name="p2-eval")
    graph.invoke(inputs, {**cfg, "configurable": {"thread_id": "t1"}})     # every LLM/tool call → one Langfuse trace
    lf_score(trace_id, "correct", 1, comment="mentions 1,240")             # attach an eval score to that trace
    lf_flush()                                                              # send everything before the script ends

Keys come from ~/labs/.env: LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_HOST.
No keys or no package → everything still runs; nothing is sent; lf_on() is False.

We also forgive the common copy-paste mistakes from the Langfuse "setup" snippet:
LANGFUSE_BASE_URL used instead of LANGFUSE_HOST, quotes/spaces around the value,
a trailing slash on the host, a missing https://, and the public/secret keys pasted
in swapped order. This is what usually causes a 401 "Unauthorized" on export.
"""
from __future__ import annotations

import os

_client = None
_normalized = False


def _clean(v):
    return v.strip().strip('"').strip("'").strip() if v else v


def _normalize_env():
    """Fix the usual .env typos in place so the Langfuse SDK reads clean values."""
    global _normalized
    # host: accept LANGFUSE_BASE_URL / LANGFUSE_BASEURL as aliases of LANGFUSE_HOST
    host = _clean(os.getenv("LANGFUSE_HOST") or os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_BASEURL"))
    if host:
        host = host.rstrip("/")
        if not host.startswith("http"):
            host = "https://" + host
        os.environ["LANGFUSE_HOST"] = host
    # keys: strip quotes/spaces
    pub, sec = _clean(os.getenv("LANGFUSE_PUBLIC_KEY")), _clean(os.getenv("LANGFUSE_SECRET_KEY"))
    # if they pasted them swapped (public looks like a secret and vice-versa), swap back
    if pub and sec and pub.startswith("sk-") and sec.startswith("pk-"):
        pub, sec = sec, pub
    if pub:
        os.environ["LANGFUSE_PUBLIC_KEY"] = pub
    if sec:
        os.environ["LANGFUSE_SECRET_KEY"] = sec
    _normalized = True


def lf_on() -> bool:
    if not _normalized:
        _normalize_env()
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
        if not _normalized:
            _normalize_env()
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
