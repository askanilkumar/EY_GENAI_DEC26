"""Run a LangGraph graph step by step, and handle "human approval" pauses.

    final, pauses = run_graph(graph, {"application": text}, thread_id="A-101",
                              decide=lambda question: {"approved": True, "by": "Asha"})

- Streams every node as it finishes (stream_mode="updates") and prints one line per node.
- When a node calls interrupt(...), the graph PAUSES and saves its state (checkpointer).
  We show the question, get a decision (from `decide`), and RESUME with Command(resume=decision).
"""
from __future__ import annotations

import json

from langgraph.types import Command


def _brief(update) -> str:
    if not isinstance(update, dict):
        return ""
    parts = []
    for k, v in update.items():
        if k in ("audit", "messages"):
            continue
        s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
        parts.append(f"{k}={s[:70] + ('…' if len(s) > 70 else '')}")
    return ", ".join(parts)[:150]


def run_graph(graph, inputs, thread_id: str, decide=None, show=True, indent="     ", config_extra=None):
    """Returns (final_state_values, list_of_pause_payloads)."""
    config = {"configurable": {"thread_id": thread_id}, **(config_extra or {})}
    pauses, payload = [], inputs
    for _ in range(10):                                     # at most 10 approval rounds
        paused = None
        for chunk in graph.stream(payload, config, stream_mode="updates"):
            for node, update in chunk.items():
                if node == "__interrupt__":
                    paused = update[0].value
                elif show:
                    print(f"{indent}▶ {node:<16} {_brief(update)}")
        if paused is None:
            break
        pauses.append(paused)
        if show:
            print(f"{indent}⏸  PAUSED for human approval: {json.dumps(paused, ensure_ascii=False, default=str)[:220]}")
        if decide is None:
            return graph.get_state(config).values, pauses      # leave it paused (e.g. the app shows buttons)
        decision = decide(paused)
        if show:
            print(f"{indent}▶ human decision  {json.dumps(decision, ensure_ascii=False)}")
        payload = Command(resume=decision)
    return graph.get_state(config).values, pauses
