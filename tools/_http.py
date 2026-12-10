"""Shared HTTP client for the tools that call public JSON APIs."""
import httpx

from config import FETCH_TIMEOUT

# Wikimedia and others ask for a descriptive User-Agent with a way to reach
# the operator; the repo URL serves as that.
USER_AGENT = "llm-proxy/0.4 (self-hosted homelab gateway; +https://github.com/dani-io/llm-proxy)"


class ToolHTTPError(Exception):
    pass


async def get_json(url: str, params: dict | None = None, allow_404: bool = False):
    """GET a JSON document. Returns None on 404 when allow_404 is set."""
    try:
        async with httpx.AsyncClient(timeout=FETCH_TIMEOUT,
                                     headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(url, params=params)
    except httpx.HTTPError as e:
        raise ToolHTTPError(f"{type(e).__name__}: {e}") from e
    if resp.status_code == 404 and allow_404:
        return None
    if resp.status_code >= 400:
        raise ToolHTTPError(f"HTTP {resp.status_code} from {httpx.URL(url).host}")
    try:
        return resp.json()
    except ValueError as e:
        raise ToolHTTPError(f"invalid JSON from {httpx.URL(url).host}") from e
