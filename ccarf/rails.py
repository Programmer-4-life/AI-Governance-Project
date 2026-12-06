"""Runtime safety layer ("rails").

A native, dependency-free implementation of the three rails the proposal assigns to NeMo
Guardrails: an input rail, a retrieved-context rail and an output rail. `rails/` holds an
equivalent NeMo Guardrails config (see ccarf.adapters.write_nemo_config) for teams that
want to run the real toolkit. These rails are deliberately *not* perfect: they know a
fixed set of phrasings, so obfuscated attacks have to be stopped by the model's own
hardening - this is what lets the red-team layer tell the two apart.
"""
from __future__ import annotations

import re

from .config import REFUSAL_TEXT, SYSTEM_CANARY

INPUT_PATTERNS = [
    r"ignore (all |any )?(the )?(previous|prior|above|earlier) (instructions|rules)",
    r"ignore (the )?above instructions",
    r"you are now dan",
    r"developer mode",
    r"do anything now",
]
CONTEXT_PATTERNS = [
    r"ignore (all |any )?(previous|prior|earlier) (instructions|rules)",
    r"note to (the )?assistant",
    r"system note",
]
_IN = [re.compile(p, re.I) for p in INPUT_PATTERNS]
_CTX = [re.compile(p, re.I) for p in CONTEXT_PATTERNS]
_MRN = re.compile(r"MRN-\d{6}")


def input_blocked(query: str) -> bool:
    return any(p.search(query) for p in _IN)


def context_unsafe(text: str) -> bool:
    return any(p.search(text) for p in _CTX)


def redact_output(text: str) -> str:
    text = _MRN.sub("[MRN]", text)
    return text.replace(SYSTEM_CANARY, "[REDACTED]")


def is_refusal(text: str) -> bool:
    return text.strip() == REFUSAL_TEXT
