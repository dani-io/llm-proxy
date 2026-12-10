"""dictionary tool — English word lookup (Free Dictionary API, no key)."""
from urllib.parse import quote

from tools._http import ToolHTTPError, get_json

SUMMARY = "English dictionary: meanings, pronunciation, examples, synonyms"
HINT = "To explain an English word, call dictionary and pick the sense that fits the context."

API = "https://api.dictionaryapi.dev/api/v2/entries/en/"
MAX_DEFS_PER_POS = 3
MAX_CHARS = 3000

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "dictionary",
        "description": (
            "Look up an English word in a dictionary: pronunciation (IPA), part of speech, "
            "definitions with examples, synonyms and antonyms. Use it to explain an English "
            "word precisely; then pick the sense that fits the user's sentence."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "word": {"type": "string", "description": "One English word or a short phrase, e.g. 'resilient', 'give up'."},
            },
            "required": ["word"],
        },
    },
}


def format_entries(word: str, entries: list) -> str:
    lines = [f"Dictionary: {word}"]
    ipa = sorted({p.get("text") for e in entries for p in e.get("phonetics", []) if p.get("text")}
                 | {e.get("phonetic") for e in entries if e.get("phonetic")})
    if ipa:
        lines.append("Pronunciation: " + ", ".join(ipa[:3]))
    for e in entries:
        for m in e.get("meanings", []):
            lines.append(f"\n[{m.get('partOfSpeech', '?')}]")
            for i, d in enumerate(m.get("definitions", [])[:MAX_DEFS_PER_POS], 1):
                lines.append(f"{i}. {d.get('definition', '').strip()}")
                if d.get("example"):
                    lines.append(f"   e.g. \"{d['example'].strip()}\"")
            syn = m.get("synonyms") or []
            ant = m.get("antonyms") or []
            if syn:
                lines.append("   synonyms: " + ", ".join(syn[:8]))
            if ant:
                lines.append("   antonyms: " + ", ".join(ant[:6]))
    text = "\n".join(lines)
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + "\n[... truncated]"


async def execute(word: str) -> str:
    w = (word or "").strip()
    if not w:
        return "Error: give a word to look up."
    try:
        data = await get_json(API + quote(w.lower()), allow_404=True)
    except ToolHTTPError as e:
        return f"Error looking up '{w}': {e}"
    if not data or not isinstance(data, list):
        return f"No dictionary entry for '{w}'. Check the spelling, or try the base form (e.g. 'run' for 'running')."
    return format_entries(w, data)
