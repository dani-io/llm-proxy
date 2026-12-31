# llm-proxy

OpenAI-compatible gateway in front of llama-server and any external
OpenAI-compatible API, with server-side tool calling.

## Features

- **Multi-provider routing** — the request's `model` picks a provider from
  `providers.yaml` (local llama-server, OpenRouter, any OpenAI-compatible API).
  Unknown or missing model → `default_model`.
- **Server tools** — tools the proxy runs itself, in a loop (max
  `MAX_TOOL_LOOPS` rounds), for any model with `tools: true`, local or
  external. Each key gets only the tools it is allowed (see below).
- **Client tools pass through** — tools sent by the client (e.g. OpenCode) are
  merged with the server tools; when the model calls a client tool, the
  response goes back to the client untouched.
- **Fallback** — on any upstream error (network, 429, 5xx, bad key…) the
  request switches to the model's `fallback` and stays there.
- **Images** — OpenAI-style `image_url` parts pass through to vision models
  (`gemma-local` included; JPEG/PNG). See *Images (vision)*.
- **True streaming** — every turn is streamed live; tool-call turns are run
  silently, and no answer is generated twice.
- **API keys per project** — the model API only accepts keys issued in the
  admin panel (`Authorization: Bearer llp_…`, the `api_key` of any OpenAI SDK).
  Each key has its allowed models, its allowed server tools (none / a list /
  all), daily and 30-day token limits, an expiry and an on/off switch; usage is
  counted per key.

## Server tools

| Tool | What it does | Source |
|------|--------------|--------|
| `web_search` | Web search: title, URL, snippet (max `SEARCH_MAX_RESULTS`) | self-hosted SearXNG |
| `fetch_url` | A public page or PDF as clean text (max 8000 chars) | the site itself |
| `wikipedia` | Best-matching article summary + link + other matches, `en` or `fa` | Wikipedia REST API |
| `dictionary` | English word: IPA, part of speech, definitions, examples, synonyms | dictionaryapi.dev |
| `weather` | Current weather + daily forecast (1–7 days) for a place | Open-Meteo |
| `get_datetime` | Current date/time in a time zone (default Tehran), Jalali + Gregorian | local clock |
| `calculate` | Exact arithmetic (`ast`-checked, no code execution) | local |

Every tool's schema is sent with every request of a key that may use it, which
costs tokens and can confuse small models — give a key only the tools its
project needs.

**Tool hints** (per key, on by default): when a request is offered server
tools, the proxy adds a short system message — one line per offered tool on
when to use it (e.g. never do arithmetic in its head: call `calculate`) and one
asking the model to answer in the user's language. It is appended to the
client's own system message if there is one. Small local models follow this far
better than the tool descriptions alone; it costs up to ~200 tokens per request.
Each tool's line is its `HINT`.

`wikipedia` searches Persian Wikipedia when the query is in Persian script and
the model gave no `lang`. A tool lives in `tools/<name>.py` (`TOOL_SCHEMA`, `SUMMARY`,
async `execute`) and is registered in `tools/__init__.py`.

`fetch_url` only fetches public addresses: private, loopback, link-local and
other reserved IPs, LAN names (`.bp`, `.local`, …) and redirects to any of them
are refused, because the model API is reachable from the internet (SSRF).
Downloads stop at 10 MB; PDFs are read up to 30 pages.

## Admin panel

Served by the same process on `ADMIN_PORT` (default **8002**), separate from
the model API:

- **Dashboard** — today's requests, errors, tokens, latency; model and provider health
- **Chat** — a chat UI for Daniel, also on its own domain `http://chat.bp` (see below)
- **API Keys** — one key per project: allowed models, token limits (Tehran day /
  last 30 days), expiry, rotate; usage and estimated cost per project and per model
- **Models** — health, usage, price, and a one-click test call per model
- **Providers** — health, key hint, and *Check now* (`GET /models`, no quota) with
  a searchable list of upstream model ids
- **Usage** — requests per model and tokens over 24h / 7d / 30d / 90d, with estimated cost
- **Requests** — the request log (metadata only — prompts are never stored here)

### Cost estimates

Each model can have a price in USD per 1M input and output tokens (*Models →
Edit*, or `price: {input: 0.75, output: 3.75}` in `providers.yaml`). OpenRouter
models get a *Fetch from OpenRouter* button that reads the price from its model
list. A LAN model without a price counts as free; an external one without a
price stays unknown and is marked `+` / *no price* in the panel.

- Every request stores its cost (`requests.cost`) when it is logged, from the
  price at that moment. A later price change affects only new requests, so
  history stays right when a provider changes its rates.
- Giving a price to a model fills in the cost of its earlier requests that had
  none (also at startup).
- It is an **estimate**: cached-input discounts, long-context tiers and other
  billing details are not modelled. Thinking tokens are counted as output, as
  providers bill them.

The first visit creates the single admin account. Data lives in
`data/stats.db` (SQLite, 90-day retention). Health comes from real traffic
plus a probe every 5 minutes.

### Chat (`chat.bp`)

The same panel opened as `http://chat.bp` shows only the chat, full screen (it
also sits in the panel's menu as **Chat**). It uses the admin login.

- Each conversation runs **as an API key chosen in the page** — that key's
  models, server tools, tool hints and limits apply, and its usage counts on
  the key (request source `chat`). Pick the model per message.
- Answers stream; server tool calls appear as cards with their arguments and
  result (an extra `llmproxy_tool` event; an API client gets it in a streamed
  answer only when it sends the header `X-LLMProxy-Tool-Events: 1`). Another
  header, `X-LLMProxy-Server-Tools: calculate,get_datetime`, limits one request
  to those of the key's server tools, e.g. to keep private text off the web.
- Markdown with per-paragraph text direction, so Persian and English mix
  correctly; Vazirmatn is bundled. Stop, regenerate, copy, rename, delete, and
  an optional system prompt per conversation.
- **Reasoning** (local models only, 💡 in the composer): Default / Off / Low /
  Medium / High / Max, like llama-server's own UI — sent as
  `reasoning_budget_tokens` 0 / 512 / 2048 / 8192 / -1, with
  `chat_template_kwargs.enable_thinking` false for Off and true for the
  others. Default sends neither, so llama-server's own setting applies
  (e.g. `--reasoning off` keeps thinking off unless a level is picked). The model's thinking
  (`reasoning_content`) streams into a collapsible *Thinking* block and is saved
  with the answer. The proxy never sends these two llama.cpp-only fields to an
  external model, whoever the caller is.
- **History is stored** in `data/chats.db` (separate from `stats.db`), only for
  the admin chat. Deleting a conversation deletes its messages.

The UI source is in `admin-ui/` (React + Vite + Tailwind, same style as
sms-panel). The built `admin-ui/dist` is committed, so the server needs no
Node. After UI changes: `cd admin-ui && npm install && npm run build`.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cp providers.example.yaml providers.yaml   # optional — without it only LLAMA_URL is used
python server.py      # model API on PORT, admin panel on ADMIN_PORT
```

API keys go in `.env` (e.g. `OPENROUTER_API_KEY=...`) and are referenced from
`providers.yaml` via `api_key_env`. A provider with an empty key is skipped.
Restart after editing either file.

## Endpoints

- `GET /health` — `{"status": "ok"}` only, no key needed (Uptime Kuma). It is
  public, so it lists no models or tools — those are in the admin panel
- `GET /v1/models` — the models this key may use, with provider, tool support,
  fallback and external flag
- `POST /v1/chat/completions` — OpenAI-compatible, streaming and non-streaming

`/v1/*` needs `Authorization: Bearer <key>`. Errors use the OpenAI shape
(`{"error": {"message", "type", "code"}}`):

| HTTP | code | when |
|------|------|------|
| 401 | `missing_api_key` / `invalid_api_key` | no key, or unknown key |
| 403 | `api_key_disabled` / `api_key_expired` | key switched off or past its expiry |
| 403 | `model_not_allowed` | the key may not use the requested model |
| 429 | `daily_limit_reached` / `monthly_limit_reached` | token limit used up (`Retry-After` until 00:00 Tehran) |

A missing or unknown `model` goes to the default model, or to the key's first
allowed model when the default isn't one of them. Fallback only moves to models
the key may use. Limits are checked before a request starts, so a single
request can go slightly over.

Using it from a project on Coolify: store the key as a secret env var and point
the OpenAI client at the proxy.

```python
import os
from openai import OpenAI

client = OpenAI(base_url="http://llm.bp/v1", api_key=os.environ["LLM_API_KEY"])
```

## Using it

### 1. Issue a key

Admin panel → **API Keys** → **New key**: one key per project (name it after
the project), pick its models, set limits if needed. The key is shown once —
store it in Bitwarden. Lost it? **Rotate** issues a new one; the old one stops
working at once.

### 2. Point the client at the proxy

Any OpenAI-compatible client works: base URL `http://llm.bp/v1`, the key as
`api_key`, and one of the key's model names as `model`.

```bash
curl http://llm.bp/v1/chat/completions \
  -H "Authorization: Bearer $LLM_API_KEY" -H "Content-Type: application/json" \
  -d '{"model":"gemma-local","messages":[{"role":"user","content":"سلام"}]}'
```

```js
import OpenAI from 'openai'
const client = new OpenAI({ baseURL: 'http://llm.bp/v1', apiKey: process.env.LLM_API_KEY })
```

**Apps on Coolify:** add `LLM_API_KEY` as a secret env var on the app, and use
`http://llm.bp/v1` (resolved by the MikroTik like any LAN client).

### Images (vision)

`gemma-local` reads images: llama-server on hawk runs with the Gemma 4 vision
projector (`--mmproj`). Send them the OpenAI way, as a `content` list with an
`image_url` part holding a `data:` URI; the proxy passes it through unchanged
(external models with vision, such as Gemini, take the same format).

```js
const jpeg = await sharp(buf).resize({ width: 640, height: 640, fit: 'inside' }).jpeg({ quality: 85 }).toBuffer()
await client.chat.completions.create({
  model: 'gemma-local',
  messages: [{ role: 'user', content: [
    { type: 'text', text: 'یک متن جایگزین (alt) کوتاه فارسی برای این عکس بنویس.' },
    { type: 'image_url', image_url: { url: `data:image/jpeg;base64,${jpeg.toString('base64')}` } },
  ] }],
})
```

- **JPEG or PNG only for `gemma-local`.** WebP (and AVIF) give
  `400 Failed to load image or audio file`; convert first. Remote `http` image
  URLs are not fetched either: send the bytes.
- **Keep images small.** ~640 px on the long side is enough for alt text or a
  caption; a 480 px photo cost ~190 prompt tokens and ~1.3 s on the GTX 1660.
- **No PDF `file` parts on `gemma-local`.** Extract the text (e.g. `unpdf`,
  `pypdf`) and send it as text; a scanned PDF needs a model that accepts files
  (OpenRouter/Gemini) or its pages rendered to JPEG.
- One GPU: send images one after another, not in parallel batches.
- For app keys that only ask for JSON (alt text, tags): server tools **None**,
  tool hints **off**, so the proxy adds nothing to the prompt.

Example in use: DecoRay's alt-text suggestion (`src/server/ai/image-alt.ts`).

### OpenCode

The provider in `~/.config/opencode/opencode.json` (here its id is `homelab`):

```json
"provider": {
  "homelab": {
    "npm": "@ai-sdk/openai-compatible",
    "name": "llm-proxy (homelab)",
    "options": { "baseURL": "http://llm.bp/v1" },
    "models": { "gemma-local": { "name": "Gemma 4 E4B (local, private)" } }
  }
}
```

Store the key outside the config: `opencode auth login` → **Other** → provider
id **exactly the same as in the config** (`homelab`) → paste the key. Don't
leave an `apiKey` in `options` — it overrides the stored key.

OpenCode does not read `/v1/models`; it only lists the models in the config.
After adding or removing models (or changing the key's models) run:

```bash
scripts/opencode-sync-models.sh            # provider id, base URL: homelab, http://llm.bp/v1
```

It adds new models, drops ones the key can no longer use, keeps your names and
options, and writes a timestamped backup. Needs `jq`. Restart OpenCode after.

### Adding a provider

Admin panel → **Providers** → add, with a base URL ending in the API's version
path, then **Check now** to load its model list. Examples:

| Provider | Base URL |
|----------|----------|
| local llama-server | `http://192.168.10.245:8080/v1` |
| OpenRouter | `https://openrouter.ai/api/v1` |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` |

Then add models under **Models** and give them to the keys that should use
them (keys set to *All models* get them automatically).

## Troubleshooting

| Symptom | Cause / fix |
|---------|-------------|
| `401 missing_api_key` | The client sends no key. OpenCode: the provider id in `opencode auth login` must match the config's id. |
| `401 invalid_api_key` | Wrong or rotated key — or an `apiKey: "none"` left in OpenCode's `options`, which wins over the stored key. |
| `403 api_key_disabled` / `api_key_expired` | Enable the key, or extend/clear its expiry in **API Keys**. |
| `403 model_not_allowed` | The key may not use that model: edit the key's models, or pick another model. |
| `429 daily_limit_reached` / `monthly_limit_reached` | Limit used up. Raise or clear it in **API Keys**, or wait (`Retry-After`). |
| A model is missing in OpenCode | OpenCode only lists the config's models — run `scripts/opencode-sync-models.sh`. Check the model is active (Models page) and allowed for the key. |
| A model shows *Failing* | Open **Providers** for the upstream error. `scheduled maintenance`, 429 or 5xx are the provider's side; add a `fallback` to the model so requests move on. |
| Gemini: `403` / `User location is not supported` | Google blocks Iranian IPs; the request must leave through the SFO2 tunnel. |
| Provider *no API key* | Set the key on the Providers page (stored in `data/provider-keys.env`). |
| Answers arrive all at once instead of streaming | Client sent `stream: false`, or something between client and Coolify buffers. `curl -N` with `"stream": true` shows whether chunks come live. |
| `llm.bp` doesn't resolve | MikroTik static DNS: `llm.bp` and `llm-admin.bp` → `192.168.10.4`. |
| `400 Failed to load image or audio file` | `gemma-local` got a WebP/AVIF image or a PDF `file` part. Send JPEG/PNG; send PDF text as text (see *Images (vision)*). |
| A client keeps getting `401` and you don't know which | The log has a `denied 401 … ip=… host=… ua=…` line per refusal. `ip=10.0.1.1` = a container on the Coolify host itself (LAN clients show their own IP). |
| `/health` OK but every `/v1` call fails | Expected without a key — `/health` is open on purpose (Uptime Kuma). |
| Forgot the admin password | No reset in the panel. Stop the app, delete the `admin` row from `data/stats.db` (`sqlite3 stats.db "DELETE FROM admin; DELETE FROM sessions;"`), start it, and set up again — keys and stats stay. |

Logs: Coolify → Lab → llm-proxy → **Logs** (one line per request, plus tool
calls and upstream errors). Prompts are never logged. Roll back with
Coolify's **Rollback** to an earlier image; data in `/app/data` is kept.

## Privacy

The model API (`/v1/*`) never stores prompts or answers — only metadata in
`stats.db`. The one exception is the admin chat, whose conversations are kept
in `data/chats.db` until deleted.

Models whose provider is not on the LAN are marked `external: true` in
`/v1/models`. Their prompts — and any web pages fetched by tools during the
conversation — are sent to that provider. Keep private data on local models.

## Deploy

Production runs on **Coolify** (eagle CT 100, project *Lab*, app `llm-proxy`),
built from the `Dockerfile` on every push to `main`.

- Model API: `http://llm.bp/v1` (container port 8000)
- Admin panel: `http://llm-admin.bp` (container port 8002)
- Chat: `http://chat.bp` (same container port 8002; LAN only like the panel)
- Persistent volume on `/app/data`: `stats.db`, `chats.db`, `providers.yaml`,
  `provider-keys.env`, `backups/` — edit providers/keys from the admin panel
- Env vars (Coolify): `LLAMA_URL`, `LLAMA_MODEL`, `SEARXNG_URL`, `PANEL_TZ`,
  `LOG_LEVEL`, plus any `*_API_KEY` named in `providers.yaml` (as secrets)
- One replica only: the provider registry and health state live in memory
- `.bp` domains only — never put it under `*.blackport.ir` (public CF tunnel)

Run the image locally:

```bash
docker build -t llm-proxy .
docker run -p 8000:8000 -p 8002:8002 -v llm-proxy-data:/app/data llm-proxy
```

Until Nov 2026 it ran as systemd service `llm-proxy` in CT 261 on hawk
(`/opt/llm-proxy`); that CT is stopped and kept for rollback.
