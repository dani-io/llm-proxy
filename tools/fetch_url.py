"""fetch_url tool — HTTP GET + clean text (trafilatura for pages, pypdf for PDFs).

The model API is reachable from the internet, so this tool refuses anything
that is not a public address (SSRF guard): private, loopback, link-local and
other reserved IPs, LAN-only names (.bp, .local, …), and every redirect hop
is checked again.
"""
import asyncio
import io
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx
import trafilatura

from config import FETCH_TIMEOUT

SUMMARY = "Read a public web page or PDF as clean text (LAN addresses blocked)"
HINT = "To read a page or PDF the user links to, call fetch_url with that exact URL."

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "fetch_url",
        "description": (
            "Fetch a public web page or PDF and return its main text. Use it AFTER "
            "web_search when you need the full content of a specific page (article, "
            "documentation, a company's About page, a paper). Not for images."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The full URL to fetch (must start with http:// or https://).",
                },
            },
            "required": ["url"],
        },
    },
}

MAX_CONTENT_CHARS = 8000          # LLM context sanity
MAX_BYTES = 10 * 1024 * 1024      # stop downloading past 10 MB
MAX_REDIRECTS = 5
MAX_PDF_PAGES = 30
BLOCKED_SUFFIXES = (".bp", ".local", ".internal", ".lan", ".home", ".arpa", ".localhost")


class Blocked(Exception):
    pass


def _ip_ok(ip: ipaddress._BaseAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


async def check_url(url: str, resolve=None) -> None:
    """Raise Blocked unless url is http(s) to a public host."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise Blocked("only http:// and https:// URLs are allowed")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise Blocked("the URL has no host")
    if host == "localhost" or host.endswith(BLOCKED_SUFFIXES):
        raise Blocked(f"'{host}' is a local network name")
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        if not _ip_ok(literal):
            raise Blocked(f"{host} is not a public address")
        return
    if "." not in host:
        raise Blocked(f"'{host}' is not a public host name")
    resolve = resolve or (lambda h, p: asyncio.get_running_loop().getaddrinfo(
        h, p, type=socket.SOCK_STREAM))
    try:
        infos = await resolve(host, parts.port or (443 if parts.scheme == "https" else 80))
    except (socket.gaierror, OSError) as e:
        raise Blocked(f"cannot resolve '{host}': {e}") from e
    addrs = {ipaddress.ip_address(i[4][0].split("%")[0]) for i in infos}
    if not addrs or not all(_ip_ok(a) for a in addrs):
        raise Blocked(f"'{host}' resolves to a non-public address")


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    out, total = [], 0
    for i, page in enumerate(reader.pages[:MAX_PDF_PAGES]):
        t = (page.extract_text() or "").strip()
        if t:
            out.append(f"[page {i + 1}]\n{t}")
            total += len(t)
        if total > MAX_CONTENT_CHARS:
            break
    if len(reader.pages) > MAX_PDF_PAGES:
        out.append(f"[... {len(reader.pages)} pages, only the first {MAX_PDF_PAGES} read]")
    return "\n\n".join(out)


async def _get(url: str) -> tuple[str, httpx.Headers, bytes]:
    """GET with manual redirects, re-checking every hop. Returns (final url, headers, body)."""
    async with httpx.AsyncClient(timeout=FETCH_TIMEOUT, follow_redirects=False,
                                 headers={"User-Agent": "Mozilla/5.0 (llm-proxy fetch_url)"}) as client:
        for _ in range(MAX_REDIRECTS + 1):
            await check_url(url)
            async with client.stream("GET", url) as resp:
                if resp.is_redirect:
                    url = urljoin(url, resp.headers.get("location", ""))
                    continue
                resp.raise_for_status()
                body = bytearray()
                async for chunk in resp.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise Blocked(f"the response is larger than {MAX_BYTES // 1024 // 1024} MB")
                return url, resp.headers, bytes(body)
    raise Blocked(f"more than {MAX_REDIRECTS} redirects")


async def execute(url: str) -> str:
    url = (url or "").strip()
    try:
        final, headers, body = await _get(url)
    except Blocked as e:
        return f"Refused to fetch {url}: {e}."
    except httpx.HTTPError as e:
        return f"Error fetching {url}: {type(e).__name__}: {e}"

    ctype = headers.get("content-type", "").lower()
    if "pdf" in ctype or body[:5] == b"%PDF-":
        try:
            text = await asyncio.to_thread(_pdf_text, body)
        except Exception as e:  # malformed PDFs raise many different errors
            return f"Could not read the PDF at {final}: {type(e).__name__}: {e}"
        kind = "PDF"
    elif ctype.startswith(("image/", "video/", "audio/")):
        return f"{final} is {ctype.split(';')[0]}, not a text page."
    else:
        html = body.decode(httpx.Response(200, headers=headers).encoding or "utf-8", errors="replace")
        text = trafilatura.extract(html, include_comments=False, include_tables=True,
                                   no_fallback=False, output_format="markdown")
        kind = "page"

    if not text:
        return f"Could not extract readable text from {final} (may be JS-heavy, scanned or empty)."
    if len(text) > MAX_CONTENT_CHARS:
        text = text[:MAX_CONTENT_CHARS] + f"\n\n[... truncated at {MAX_CONTENT_CHARS} chars]"
    return f"Content from {final} ({kind}):\n\n{text}"
