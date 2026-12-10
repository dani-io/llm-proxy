"""Server tools the proxy runs itself. Each module has TOOL_SCHEMA (OpenAI
function schema), SUMMARY (one line for the admin panel) and an async
execute(**arguments) -> str. Order here is the order models see them in."""
from tools import calculate, dictionary, fetch_url, get_datetime, weather, web_search, wikipedia

_MODULES = (web_search, fetch_url, wikipedia, dictionary, weather, get_datetime, calculate)

TOOLS = {
    m.TOOL_SCHEMA["function"]["name"]: {"schema": m.TOOL_SCHEMA, "execute": m.execute, "summary": m.SUMMARY}
    for m in _MODULES
}
