"""agentkit — small helpers shared by the Day 3 labs, the app and the capstone kits.

    from agentkit.bank import TOOLS, get_customer, emi_amount      # Meridian tools
    from agentkit.trace import print_agent_steps, Tracer             # see what the agent did
    from agentkit.guards import mask_pii, looks_like_injection, unsafe_output
    from agentkit.runner import run_graph                            # LangGraph run with approval pauses

Java people: think of this as a small shared library jar that every lab imports.
"""
import sys
from pathlib import Path

DAY3 = Path(__file__).resolve().parents[1]
ROOT = DAY3.parent
for p in (str(ROOT), str(DAY3)):
    if p not in sys.path:
        sys.path.insert(0, p)
