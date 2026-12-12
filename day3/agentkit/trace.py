"""See what an agent did: step-by-step printing and a simple trace recorder.

print_agent_steps(messages)  → prints 🤔 thought · 🔧 tool call · 👀 observation · 💬 answer
Tracer()                      → a LangChain callback: records every model call and tool call
                                (time, tokens) and saves them as JSON lines = your audit trail.

In real projects the same data goes to LangSmith or Langfuse (set LANGSMITH_TRACING=true and
a key, and LangChain sends it automatically). Here we write it to a file so you can open it.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from langchain_core.callbacks import BaseCallbackHandler

from _shared.llm import PRICES


def short(x, n=160):
    s = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, default=str)
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n - 1] + "…"


def print_agent_steps(messages, indent="     ", width=160):
    """Prints the ReAct loop from an agent's message list. Returns the tool names in order."""
    used = []
    for m in messages:
        if m.type == "human":
            continue
        if m.type == "ai":
            text = m.content if isinstance(m.content, str) else str(m.content)
            if m.tool_calls:
                if text.strip():
                    print(f"{indent}🤔 thought      → {short(text, width)}")
                for c in m.tool_calls:
                    print(f"{indent}🔧 tool call    → {c['name']}({short(c['args'], width - 30)})")
            else:
                print(f"{indent}💬 final answer → {short(text, 400)}")
        elif m.type == "tool":
            used.append(m.name)
            print(f"{indent}👀 observation  → {short(m.content, width)}")
    return used


class Tracer(BaseCallbackHandler):
    """Records model calls and tool calls with timing and tokens. Add it with
       graph.invoke(inputs, config={"callbacks": [tracer]})"""

    def __init__(self, run_name="run"):
        self.run_id = f"{run_name}-{uuid4().hex[:6]}"
        self.events, self._t = [], {}

    # model calls
    def on_chat_model_start(self, serialized, messages, *, run_id, **kw):
        self._t[run_id] = time.perf_counter()

    def on_llm_end(self, response, *, run_id, **kw):
        ms = int((time.perf_counter() - self._t.pop(run_id, time.perf_counter())) * 1000)
        tin = tout = 0
        try:
            u = response.generations[0][0].message.usage_metadata or {}
            tin, tout = u.get("input_tokens", 0), u.get("output_tokens", 0)
        except Exception:
            pass
        tools = []
        try:
            tools = [c["name"] for c in response.generations[0][0].message.tool_calls]
        except Exception:
            pass
        self.events.append({"type": "llm", "ms": ms, "tokens_in": tin, "tokens_out": tout, "asked_for_tools": tools})

    # tool calls
    def on_tool_start(self, serialized, input_str, *, run_id, **kw):
        self._t[run_id] = (time.perf_counter(), (serialized or {}).get("name", "tool"), input_str)

    def on_tool_end(self, output, *, run_id, **kw):
        t0, name, inp = self._t.pop(run_id, (time.perf_counter(), "tool", ""))
        out = getattr(output, "content", output)
        self.events.append({"type": "tool", "name": name, "ms": int((time.perf_counter() - t0) * 1000),
                            "input": short(inp, 200), "output": short(str(out), 200)})

    def on_tool_error(self, error, *, run_id, **kw):
        t0, name, inp = self._t.pop(run_id, (time.perf_counter(), "tool", ""))
        self.events.append({"type": "tool_error", "name": name, "error": short(str(error), 200)})

    def note(self, kind, **data):
        """Add your own event, e.g. tracer.note("guardrail", rule="pii", action="masked")."""
        self.events.append({"type": kind, **data})

    def summary(self):
        llm = [e for e in self.events if e["type"] == "llm"]
        tin, tout = sum(e["tokens_in"] for e in llm), sum(e["tokens_out"] for e in llm)
        return {"llm_calls": len(llm), "tool_calls": sum(e["type"] == "tool" for e in self.events),
                "tokens_in": tin, "tokens_out": tout, "llm_ms": sum(e["ms"] for e in llm),
                "usd": round(tin / 1e6 * PRICES["chat_in"] + tout / 1e6 * PRICES["chat_out"], 6)}

    def save(self, folder: Path, extra=None):
        folder.mkdir(parents=True, exist_ok=True)
        f = folder / f"{self.run_id}.jsonl"
        head = {"type": "run", "run_id": self.run_id, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                **self.summary(), **(extra or {})}
        f.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in [head] + self.events) + "\n", encoding="utf-8")
        return f
