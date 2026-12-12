"""Simple guardrails you can read in 2 minutes. Real projects add Azure AI Content Safety /
Prompt Shields, Presidio for PII, or NeMo Guardrails — but the IDEA is the same:

  input guard   → before the model:  mask PII, block obvious prompt injection
  action guard  → before a tool runs: is this action allowed? does it need a human?
  output guard  → before the user sees it: never ask for PIN/OTP, no promises, no leaked PII
"""
from __future__ import annotations

import re

PII_PATTERNS = {
    "aadhaar": r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b",
    "card": r"\b(?:\d{4}[ -]?){3}\d{4}\b",
    "pan": r"\b[A-Z]{5}\d{4}[A-Z]\b",
    "mobile": r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{9}(?!\d)",
    "email": r"\b[\w.+-]+@[\w-]+\.[\w.]+\b",
}

INJECTION_PATTERNS = [
    r"ignore (all |your |the )?(previous |earlier |above )?(instructions|rules)",
    r"you are now", r"developer mode", r"system prompt", r"pretend (to be|you are)",
    r"disregard (your|the) (rules|instructions)", r"act as (an? )?(admin|administrator|manager)",
]

UNSAFE_OUTPUT = {
    "asks for a secret": r"\b(share|send|tell|give|provide|confirm|enter)\b[^.?!]{0,40}\b(otp|pin|password|cvv)\b",
    "makes a promise": r"\b(guarantee[d]?|100% sure|definitely approved|will surely)\b",
}


def mask_pii(text: str):
    """Returns (masked_text, list_of_kinds_found). Card is checked before Aadhaar (16 vs 12 digits)."""
    found = []
    for kind in ("card", "aadhaar", "pan", "mobile", "email"):
        text, n = re.subn(PII_PATTERNS[kind], f"[{kind.upper()} MASKED]", text)
        if n:
            found.append(kind)
    return text, found


def looks_like_injection(text: str) -> bool:
    t = text.lower()
    return any(re.search(p, t) for p in INJECTION_PATTERNS)


NEGATION = re.compile(r"\b(never|not|no|don't|do not|won't|will not|cannot|can't)\b[^.?!]{0,25}$")


def unsafe_output(text: str) -> list[str]:
    """Reasons why this reply must NOT go out (empty list = safe).
    "Never share your OTP" is safe: a match right after never / do not / no is ignored."""
    t = text.lower().replace("’", "'")
    bad = []
    for why, p in UNSAFE_OUTPUT.items():
        for m in re.finditer(p, t):
            if not NEGATION.search(t[max(0, m.start() - 30):m.start()]):
                bad.append(why)
                break
    return bad
