"""Gemini 3 thought signatures over the OpenAI-compatible API.

Gemini returns a `thought_signature` with each step's function calls, in
`tool_calls[i].extra_content.google`, and rejects the next request (HTTP 400
"Function call is missing a thought_signature") unless the history sends it
back. Most OpenAI clients (Nod, Copilot, many SDK wrappers) drop that
non-standard field. So the proxy remembers signatures by tool-call id and puts
them back into the history it forwards to Gemini; for a call it never saw (an
old history, another model's call) it uses Google's documented bypass value on
the step's first call.
"""
import copy
from collections import OrderedDict

SKIP = "skip_thought_signature_validator"
MAX_ENTRIES = 5000
_seen: "OrderedDict[str, dict]" = OrderedDict()


def is_gemini(base_url: str) -> bool:
    return "generativelanguage.googleapis.com" in base_url


def _signature(tc: dict):
    return ((tc.get("extra_content") or {}).get("google") or {}).get("thought_signature")


def remember(tool_calls) -> None:
    """Keep the extra_content of tool calls that carry a signature."""
    for tc in tool_calls or []:
        if tc.get("id") and _signature(tc):
            _seen[tc["id"]] = tc["extra_content"]
            _seen.move_to_end(tc["id"])
    while len(_seen) > MAX_ENTRIES:
        _seen.popitem(last=False)


def restore(messages: list) -> list:
    """Copy of the messages with signatures put back on assistant tool calls."""
    out = []
    for msg in messages:
        calls = msg.get("tool_calls") if msg.get("role") == "assistant" else None
        if not calls or any(_signature(tc) for tc in calls):
            out.append(msg)
            continue
        msg = copy.deepcopy(msg)
        for tc in msg["tool_calls"]:
            known = _seen.get(tc.get("id") or "")
            if known:
                tc["extra_content"] = known
        first = msg["tool_calls"][0]
        if not _signature(first):
            first.setdefault("extra_content", {}).setdefault("google", {})["thought_signature"] = SKIP
        out.append(msg)
    return out
