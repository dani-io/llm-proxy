"""Admin chat (/api/chat): conversations kept in chats.db, answers streamed
through the same pipeline as the public API, running as an API key chosen in
the page — its models, server tools, tool hints, limits and usage apply. The
stream also carries `llmproxy_tool` events so the page can show tool calls."""
import json
import logging
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

import apikeys
import proxy
from chats import chats
from providers import get_registry
from stats import store

log = logging.getLogger("llm-proxy.chat")
router = APIRouter(prefix="/api/chat")

TITLE_CHARS = 60


class ConvBody(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    key_id: int | None = None
    model: str | None = None
    system_prompt: str | None = Field(default=None, max_length=20000)


# Reasoning levels as llama-server's own web UI has them: a token budget for the
# model's thinking per request (llama.cpp only — dropped for external models).
# Default sends nothing, so llama-server's own setting applies (hawk runs it
# with --reasoning off). The other levels set enable_thinking per request.
def _think(budget: int, on: bool = True) -> dict:
    return {"reasoning_budget_tokens": budget, "chat_template_kwargs": {"enable_thinking": on}}


REASONING = {
    "off": _think(0, on=False),
    "low": _think(512),
    "medium": _think(2048),
    "high": _think(8192),
    "max": _think(-1),
}


class SendBody(BaseModel):
    content: str = Field(default="", max_length=200_000)
    key_id: int
    model: str | None = None
    regenerate: bool = False        # answer the history again, without a new user message
    reasoning: str | None = None    # default (server setting) | off | low | medium | high | max


def _conv(conv_id: int) -> dict:
    c = chats().get(conv_id)
    if not c:
        raise HTTPException(404, "Unknown conversation")
    return c


@router.get("/conversations")
async def list_conversations():
    return {"items": chats().all()}


@router.post("/conversations")
async def create_conversation(body: ConvBody):
    return chats().create(body.model_dump())


@router.get("/conversations/{conv_id}")
async def get_conversation(conv_id: int):
    return {**_conv(conv_id), "messages": chats().messages(conv_id)}


@router.patch("/conversations/{conv_id}")
async def update_conversation(conv_id: int, body: ConvBody):
    _conv(conv_id)
    data = body.model_dump(exclude_unset=True)
    if "title" in data:
        data["title"] = (data["title"] or "").strip() or "New chat"
    return chats().update(conv_id, data, touch=False)


@router.delete("/conversations/{conv_id}")
async def delete_conversation(conv_id: int):
    _conv(conv_id)
    chats().delete(conv_id)
    return {"ok": True}


@router.delete("/conversations/{conv_id}/messages/{message_id}")
async def delete_from(conv_id: int, message_id: int):
    """Delete a message and everything after it (to edit or regenerate)."""
    _conv(conv_id)
    return {"deleted": chats().delete_from(conv_id, message_id)}


def _history(conv: dict, messages: list[dict]) -> list[dict]:
    out = []
    if (conv.get("system_prompt") or "").strip():
        out.append({"role": "system", "content": conv["system_prompt"].strip()})
    for m in messages:
        if m["role"] == "assistant" and not m["content"]:
            continue                    # failed or stopped before any text
        out.append({"role": m["role"], "content": m["content"]})
    return out


@router.post("/conversations/{conv_id}/send")
async def send(conv_id: int, body: SendBody, request: Request):
    conv = _conv(conv_id)
    row = store().get_key(body.key_id)
    if not row:
        raise HTTPException(400, "Pick an API key for this chat.")
    try:
        apikeys.check_row(row)
        caller = apikeys.caller_from_row(row)
        apikeys.check_limits(caller)
    except apikeys.ApiError as e:
        return JSONResponse(e.body(), status_code=e.status)

    text = (body.content or "").strip()
    history = chats().messages(conv_id)
    if body.regenerate:
        if not history or history[-1]["role"] != "user":
            raise HTTPException(400, "Nothing to regenerate: the last message is not yours.")
    else:
        if not text:
            raise HTTPException(400, "Empty message.")
        user_msg = chats().add_message(conv_id, "user", text)
        history.append(user_msg)
        if conv["title"] == "New chat" and len(history) == 1:
            title = " ".join(text.split())
            chats().update(conv_id, {"title": title[:TITLE_CHARS] + ("…" if len(title) > TITLE_CHARS else "")},
                           touch=False)

    req = {"model": body.model, "messages": _history(conv, history), "stream": True,
           "stream_options": {"include_usage": True}, **REASONING.get(body.reasoning or "", {})}
    try:
        chain, rec = proxy.prepare(caller, req, apikeys.client_ip(request), source="chat")
    except apikeys.ApiError as e:
        return JSONResponse(e.body(), status_code=e.status)
    rec.tool_events = True
    chats().update(conv_id, {"key_id": caller.id, "model": chain[0].alias})

    async def gen():
        inner = proxy.stream_turns(req, chain, rec)
        content, reasoning, tools, usage = [], [], {}, {}
        model, error, saved = chain[0].alias, None, False

        def save(stopped=False):
            nonlocal saved
            if saved:
                return None
            saved = True
            err = error or ("stopped" if stopped else None)
            return chats().add_message(
                conv_id, "assistant", "".join(content), model=model,
                tools=list(tools.values()) or None, error=err, reasoning="".join(reasoning),
                prompt_tokens=usage.get("prompt_tokens"), completion_tokens=usage.get("completion_tokens"))

        try:
            async for line in inner:
                data = line[6:].strip() if line.startswith("data: ") else ""
                if data == "[DONE]":
                    continue                # sent after the reply is saved
                try:
                    chunk = json.loads(data) if data else {}
                except ValueError:
                    chunk = {}
                if "llmproxy_tool" in chunk:
                    ev = chunk["llmproxy_tool"]
                    tools[ev.get("id") or ev["name"]] = ev
                elif "error" in chunk:
                    error = (chunk["error"] or {}).get("message") or "upstream error"
                else:
                    model = chunk.get("model") or model
                    if chunk.get("usage"):
                        usage = dict(chunk["usage"])    # the proxy sends one total at the end
                    for ch in chunk.get("choices") or []:
                        delta = ch.get("delta") or {}
                        if delta.get("content"):
                            content.append(delta["content"])
                        thought = delta.get("reasoning_content") or delta.get("reasoning")
                        if thought:
                            reasoning.append(thought)
                yield line
            msg = save()
            yield proxy.sse({"llmproxy_saved": msg})
            chats().update(conv_id, {})
            yield "data: [DONE]\n\n"
        finally:
            save(stopped=True)              # browser hung up mid-answer: keep what arrived
            try:
                await inner.aclose()
            except Exception:
                pass

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.get("/options")
async def options():
    """Keys (with their models) and models for the pickers."""
    reg = get_registry()
    keys = []
    for k in store().list_keys():
        models = apikeys.parse_models(k["models"])
        keys.append({
            "id": k["id"], "name": k["name"], "active": bool(k["active"]),
            "expired": bool(k["expires_at"] and k["expires_at"] <= time.time()),
            "models": [m for m in reg.models if models is None or m in models],
            "tools": apikeys.parse_models(k["allowed_tools"]),
        })
    models = [{"id": m.alias, "external": m.external, "tools": m.tools,
               "description": m.description, "default": m.alias == reg.default_model}
              for m in reg.models.values()]
    return {"keys": keys, "models": models}
