"""wikipedia tool — search Wikipedia (English or Persian) and return a summary."""
from urllib.parse import quote

from tools._http import ToolHTTPError, get_json

SUMMARY = "Wikipedia search + summary, English or Persian"
HINT = "For encyclopedic facts call wikipedia; use lang 'fa' when the user writes in Persian."

LANGS = ("en", "fa")

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "wikipedia",
        "description": (
            "Search Wikipedia and return the summary of the best-matching article, with its "
            "link and other matching titles. Prefer it over web_search for encyclopedic facts "
            "(people, places, history, science, definitions of concepts)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to look up, e.g. 'Persepolis' or 'تخت جمشید'."},
                "lang": {"type": "string", "enum": list(LANGS),
                         "description": "Wikipedia language: 'en' or 'fa' (Persian). Default: 'fa' for a query in Persian script, else 'en'."},
            },
            "required": ["query"],
        },
    },
}


def _is_persian(text: str) -> bool:
    return any("\u0600" <= c <= "\u06ff" or "\ufb50" <= c <= "\ufeff" for c in text)


async def execute(query: str, lang: str | None = None) -> str:
    q = (query or "").strip()
    if not q:
        return "Error: give something to look up."
    if lang not in LANGS:
        lang = "fa" if _is_persian(q) else "en"
    base = f"https://{lang}.wikipedia.org"
    try:
        found = await get_json(f"{base}/w/rest.php/v1/search/page", {"q": q, "limit": 5})
        pages = (found or {}).get("pages") or []
        if not pages:
            return f"No {lang} Wikipedia article matches '{q}'."
        top = pages[0]
        summary = await get_json(f"{base}/api/rest_v1/page/summary/{quote(top['key'], safe='')}",
                                 allow_404=True) or {}
    except ToolHTTPError as e:
        return f"Error searching Wikipedia: {e}"

    title = summary.get("title") or top.get("title")
    url = ((summary.get("content_urls") or {}).get("desktop") or {}).get("page") \
        or f"{base}/wiki/{quote(top['key'])}"
    lines = [f"Wikipedia ({lang}): {title}"]
    desc = summary.get("description") or top.get("description")
    if desc:
        lines.append(desc)
    lines += ["", (summary.get("extract") or top.get("excerpt") or "(no summary)").strip(), "", f"Source: {url}"]
    others = [p.get("title") for p in pages[1:] if p.get("title")]
    if others:
        lines.append("Other matches: " + "; ".join(others))
    return "\n".join(lines)
