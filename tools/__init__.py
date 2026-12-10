"""Server tools the proxy runs itself. Each module has TOOL_SCHEMA (OpenAI
function schema), SUMMARY (one line for the admin panel) and an async
execute(**arguments) -> str, plus HINT: one line for the optional system
message that tells small models when to use the tool. Order here is the order
models see them in."""
from tools import calculate, dictionary, fetch_url, get_datetime, weather, web_search, wikipedia

_MODULES = (web_search, fetch_url, wikipedia, dictionary, weather, get_datetime, calculate)

TOOLS = {
    m.TOOL_SCHEMA["function"]["name"]: {"schema": m.TOOL_SCHEMA, "execute": m.execute,
                                        "summary": m.SUMMARY, "hint": m.HINT}
    for m in _MODULES
}


LANGUAGE_HINT = "Answer in the same language the user writes in (Persian → Persian), even when a tool returns English."


def hint_text(names) -> str:
    """The system-message text for these server tools (in registry order)."""
    lines = [LANGUAGE_HINT] + [t["hint"] for n, t in TOOLS.items() if n in names]
    return "Tool use:\n" + "\n".join(f"- {line}" for line in lines)
