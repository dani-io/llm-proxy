import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import '@fontsource-variable/vazirmatn'
import { api } from '../lib/api'
import { AUTH_REQUIRED_EVENT, getApiUrl } from '../lib/settings'
import { copyText } from '../lib/clipboard'
import { formatCompact, formatRelative } from '../lib/format'
import { useToast } from '../components/toast-context'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { Spinner } from '../components/ui'

const LAST_KEY = 'llmp-chat-key'
const CHAT_FONT = { fontFamily: "'Vazirmatn Variable', Vazirmatn, ui-sans-serif, system-ui, sans-serif" }

function loadLastKey() {
  try {
    return Number(localStorage.getItem(LAST_KEY)) || null
  } catch {
    return null
  }
}
function saveLastKey(id) {
  try {
    localStorage.setItem(LAST_KEY, String(id))
  } catch {
    /* private window: just don't remember */
  }
}

// ── Icons ──
const Svg = ({ d, className = 'h-4 w-4' }) => (
  <svg className={className} fill="none" viewBox="0 0 24 24" strokeWidth={1.8} stroke="currentColor" aria-hidden="true">
    <path strokeLinecap="round" strokeLinejoin="round" d={d} />
  </svg>
)
const PLUS = 'M12 4.5v15m7.5-7.5h-15'
const SEND = 'M6 12 3.269 3.125A59.769 59.769 0 0 1 21.485 12 59.768 59.768 0 0 1 3.27 20.875L5.999 12Zm0 0h7.5'
const STOP = 'M5.25 7.5A2.25 2.25 0 0 1 7.5 5.25h9a2.25 2.25 0 0 1 2.25 2.25v9a2.25 2.25 0 0 1-2.25 2.25h-9a2.25 2.25 0 0 1-2.25-2.25v-9Z'
const COPY = 'M15.75 17.25v3.375c0 .621-.504 1.125-1.125 1.125h-9.75a1.125 1.125 0 0 1-1.125-1.125V7.875c0-.621.504-1.125 1.125-1.125H6.75a9.06 9.06 0 0 1 1.5.124m7.5 10.376h3.375c.621 0 1.125-.504 1.125-1.125V11.25c0-4.46-3.243-8.161-7.5-8.876a9.06 9.06 0 0 0-1.5-.124H9.375c-.621 0-1.125.504-1.125 1.125v3.5m7.5 10.375H9.375a1.125 1.125 0 0 1-1.125-1.125v-9.25m12 6.625v-1.875a3.375 3.375 0 0 0-3.375-3.375h-1.5a1.125 1.125 0 0 1-1.125-1.125v-1.5a3.375 3.375 0 0 0-3.375-3.375H9.75'
const RETRY = 'M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0 3.181 3.183a8.25 8.25 0 0 0 13.803-3.7M4.031 9.865a8.25 8.25 0 0 1 13.803-3.7l3.181 3.182m0-4.991v4.99'
const TRASH = 'm14.74 9-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 0 1-2.244 2.077H8.084a2.25 2.25 0 0 1-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 0 0-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 0 1 3.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 0 0-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 0 0-7.5 0'
const MENU = 'M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25h16.5'
const GEAR = 'M10.5 6h9.75M10.5 6a1.5 1.5 0 1 1-3 0m3 0a1.5 1.5 0 1 0-3 0M3.75 6H7.5m3 12h9.75m-9.75 0a1.5 1.5 0 0 1-3 0m3 0a1.5 1.5 0 0 0-3 0m-3.75 0H7.5m9-6h3.75m-3.75 0a1.5 1.5 0 0 1-3 0m3 0a1.5 1.5 0 0 0-3 0m-9.75 0h9.75'
const WRENCH = 'M11.42 15.17 17.25 21A2.652 2.652 0 0 0 21 17.25l-5.877-5.877M11.42 15.17l2.496-3.03c.317-.384.74-.626 1.208-.766M11.42 15.17l-4.655 5.653a2.548 2.548 0 1 1-3.586-3.586l6.837-5.63m5.108-.233c.55-.164 1.163-.188 1.743-.14a4.5 4.5 0 0 0 4.486-6.336l-3.276 3.277a3.004 3.004 0 0 1-2.25-2.25l3.276-3.276a4.5 4.5 0 0 0-6.336 4.486c.091 1.076-.071 2.264-.904 2.95l-.102.085m-1.745 1.437L5.909 7.5H4.5L2.25 3.75l1.5-1.5L7.5 4.5v1.409l4.26 4.26m-1.745 1.437 1.745-1.437m6.615 8.206L15.75 15.75M4.867 19.125h.008v.008h-.008v-.008Z'

// ── Markdown with per-block text direction ──

function CodeBlock({ children, className }) {
  const toast = useToast()
  const text = String(children).replace(/\n$/, '')
  const lang = /language-(\w+)/.exec(className || '')?.[1]
  return (
    <div className="group relative my-2" dir="ltr">
      <div className="flex items-center justify-between rounded-t-lg bg-slate-800 px-3 py-1 text-[11px] text-slate-400">
        <span>{lang || 'code'}</span>
        <button
          type="button"
          onClick={() => copyText(text).then(() => toast.success('Copied'), (e) => toast.error(e.message))}
          className="rounded px-1.5 py-0.5 hover:bg-slate-700 hover:text-slate-100"
        >
          Copy
        </button>
      </div>
      <pre className="overflow-x-auto rounded-b-lg bg-slate-900 p-3 font-mono text-[12.5px] leading-relaxed text-slate-100">
        <code>{text}</code>
      </pre>
    </div>
  )
}

const MD = {
  p: (props) => <p dir="auto" className="my-2 leading-7" {...props} />,
  li: (props) => <li dir="auto" className="my-0.5 leading-7" {...props} />,
  ul: (props) => <ul dir="auto" className="my-2 list-disc ps-6" {...props} />,
  ol: (props) => <ol dir="auto" className="my-2 list-decimal ps-6" {...props} />,
  h1: (props) => <h3 dir="auto" className="mt-4 mb-2 text-lg font-semibold" {...props} />,
  h2: (props) => <h3 dir="auto" className="mt-4 mb-2 text-base font-semibold" {...props} />,
  h3: (props) => <h4 dir="auto" className="mt-3 mb-1.5 font-semibold" {...props} />,
  blockquote: (props) => <blockquote dir="auto" className="my-2 border-s-4 border-slate-200 ps-3 text-slate-600" {...props} />,
  a: (props) => <a className="text-blue-600 underline" target="_blank" rel="noreferrer" {...props} />,
  table: (props) => (
    <div className="my-2 overflow-x-auto">
      <table dir="auto" className="min-w-full border-collapse text-sm" {...props} />
    </div>
  ),
  th: (props) => <th className="border border-slate-200 bg-slate-50 px-2 py-1 text-start font-medium" {...props} />,
  td: (props) => <td className="border border-slate-200 px-2 py-1" {...props} />,
  code: ({ className, children, ...rest }) => {
    const block = /language-/.test(className || '') || String(children).includes('\n')
    return block ? (
      <CodeBlock className={className}>{children}</CodeBlock>
    ) : (
      <code dir="ltr" className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[0.9em] text-slate-800" {...rest}>
        {children}
      </code>
    )
  },
  pre: ({ children }) => <>{children}</>,
}

function Markdown({ text }) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={MD}>
      {text}
    </ReactMarkdown>
  )
}

// ── Pieces of a message ──

function prettyArgs(raw) {
  try {
    const obj = JSON.parse(raw || '{}')
    const vals = Object.values(obj)
    return vals.length === 1 ? String(vals[0]) : JSON.stringify(obj)
  } catch {
    return raw
  }
}

function ToolCard({ tool }) {
  const running = tool.status === 'running'
  return (
    <details className="group my-1.5 rounded-lg border border-violet-200 bg-violet-50/60 text-sm" dir="ltr">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-1.5 text-violet-800">
        {running ? <Spinner className="h-3.5 w-3.5" /> : <Svg d={WRENCH} className="h-3.5 w-3.5" />}
        <span className="font-mono text-xs font-semibold">{tool.name}</span>
        <span className="min-w-0 truncate font-mono text-xs text-violet-600" dir="auto">
          {prettyArgs(tool.arguments)}
        </span>
        <span className="ms-auto shrink-0 text-[11px] text-violet-500">{running ? 'running…' : 'result ▾'}</span>
      </summary>
      {!running && (
        <pre
          dir="auto"
          className="max-h-72 overflow-auto border-t border-violet-200 px-3 py-2 font-mono text-[11.5px] leading-relaxed whitespace-pre-wrap text-slate-700"
        >
          {tool.result}
        </pre>
      )}
    </details>
  )
}

function UserMessage({ m }) {
  return (
    <div className="flex justify-end">
      <div
        dir="auto"
        className="max-w-[85%] rounded-2xl rounded-ee-md bg-blue-600 px-4 py-2.5 leading-7 whitespace-pre-wrap text-white"
      >
        {m.content}
      </div>
    </div>
  )
}

function AssistantMessage({ m, streaming, onRegenerate }) {
  const toast = useToast()
  const tokens = (m.prompt_tokens || 0) + (m.completion_tokens || 0)
  return (
    <div className="group">
      {(m.tools ?? []).map((t, i) => (
        <ToolCard key={t.id ?? i} tool={t} />
      ))}
      {m.content ? (
        <div className="text-[15px] text-slate-800">
          <Markdown text={m.content} />
        </div>
      ) : streaming ? (
        <div className="flex items-center gap-2 py-2 text-sm text-slate-400">
          <Spinner className="h-4 w-4" /> thinking…
        </div>
      ) : null}
      {m.error && (
        <p
          className={`mt-1 inline-block rounded px-2 py-0.5 text-xs ${
            m.error === 'stopped' ? 'bg-slate-100 text-slate-500' : 'bg-red-50 text-red-700'
          }`}
          dir="ltr"
        >
          {m.error === 'stopped' ? 'stopped' : m.error}
        </p>
      )}
      {!streaming && (
        <div className="mt-1 flex items-center gap-1 text-[11px] text-slate-400 opacity-70 group-hover:opacity-100" dir="ltr">
          {m.model && <span className="font-mono">{m.model}</span>}
          {tokens > 0 && <span>· {formatCompact(tokens)} tokens</span>}
          {m.content && (
            <button
              type="button"
              title="Copy"
              className="ms-1 rounded p-1 hover:bg-slate-100 hover:text-slate-600"
              onClick={() => copyText(m.content).then(() => toast.success('Copied'), (e) => toast.error(e.message))}
            >
              <Svg d={COPY} className="h-3.5 w-3.5" />
            </button>
          )}
          {onRegenerate && (
            <button type="button" title="Regenerate" className="rounded p-1 hover:bg-slate-100 hover:text-slate-600" onClick={onRegenerate}>
              <Svg d={RETRY} className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      )}
    </div>
  )
}

// ── Streaming ──

/** POST a message and feed the SSE reply to onEvent. Resolves when the stream ends. */
async function streamSend(convId, body, signal, onEvent) {
  const res = await fetch(`${getApiUrl()}/chat/conversations/${convId}/send`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'same-origin',
    body: JSON.stringify(body),
    signal,
  })
  if (!res.ok) {
    if (res.status === 401) window.dispatchEvent(new Event(AUTH_REQUIRED_EVENT))
    let msg = `Request failed (HTTP ${res.status})`
    try {
      const j = await res.json()
      msg = j?.error?.message || j?.detail || msg
    } catch {
      /* not JSON */
    }
    throw new Error(msg)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    let nl
    while ((nl = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, nl).trim()
      buf = buf.slice(nl + 1)
      if (!line.startsWith('data:')) continue
      const data = line.slice(5).trim()
      if (data === '[DONE]') return
      try {
        onEvent(JSON.parse(data))
      } catch {
        /* partial or foreign line */
      }
    }
  }
}

// ── Page ──

export default function Chat({ fullscreen = false, onLogout }) {
  const toast = useToast()
  const [options, setOptions] = useState(null)
  const [convs, setConvs] = useState([])
  const [conv, setConv] = useState(null) // { ...conversation, messages }
  const [keyId, setKeyId] = useState(null)
  const [model, setModel] = useState('')
  const [input, setInput] = useState('')
  const [draft, setDraft] = useState(null) // assistant message being streamed
  const [busy, setBusy] = useState(false)
  const [showSystem, setShowSystem] = useState(false)
  const [systemText, setSystemText] = useState('')
  const [sidebar, setSidebar] = useState(false)
  const [confirm, setConfirm] = useState(null)
  const [editingTitle, setEditingTitle] = useState(false)
  const abortRef = useRef(null)
  const bottomRef = useRef(null)
  const inputRef = useRef(null)

  const keys = useMemo(() => (options?.keys ?? []).filter((k) => k.active && !k.expired), [options])
  const key = keys.find((k) => k.id === keyId)
  const keyModels = key?.models ?? []

  const refreshList = useCallback(async () => {
    try {
      setConvs((await api.listConversations()).items)
    } catch (e) {
      toast.error(e.message)
    }
  }, [toast])

  const openConv = useCallback(
    async (id) => {
      try {
        const c = await api.getConversation(id)
        setConv(c)
        setSystemText(c.system_prompt ?? '')
        setShowSystem(false)
        setEditingTitle(false)
        if (c.key_id) setKeyId(c.key_id)
        if (c.model) setModel(c.model)
        setSidebar(false)
      } catch (e) {
        toast.error(e.message)
      }
    },
    [toast],
  )

  useEffect(() => {
    ;(async () => {
      try {
        const opts = await api.chatOptions()
        setOptions(opts)
        const usable = opts.keys.filter((k) => k.active && !k.expired)
        const last = loadLastKey()
        const pick = usable.find((k) => k.id === last) ?? usable.find((k) => k.name === 'chat') ?? usable[0]
        if (pick) setKeyId(pick.id)
        const list = (await api.listConversations()).items
        setConvs(list)
        if (list.length) openConv(list[0].id)
      } catch (e) {
        toast.error(e.message)
      }
    })()
  }, [openConv, toast])

  // keep the model valid for the chosen key
  useEffect(() => {
    if (!key) return
    if (!keyModels.includes(model)) {
      const def = options?.models.find((m) => m.default && keyModels.includes(m.id))
      setModel(def?.id ?? keyModels[0] ?? '')
    }
  }, [key, keyModels, model, options])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'end' })
  }, [conv?.messages?.length, draft])

  const newChat = async () => {
    try {
      const c = await api.createConversation({ key_id: keyId, model })
      setConv({ ...c, messages: [] })
      setSystemText('')
      setConvs((l) => [c, ...l])
      setSidebar(false)
      inputRef.current?.focus()
    } catch (e) {
      toast.error(e.message)
    }
  }

  const run = async ({ content = '', regenerate = false }) => {
    if (!keyId) {
      toast.error('Pick an API key first')
      return
    }
    let c = conv
    if (!c) {
      try {
        c = { ...(await api.createConversation({ key_id: keyId, model })), messages: [] }
        setConv(c)
      } catch (e) {
        toast.error(e.message)
        return
      }
    }
    if (!regenerate) {
      setConv((cur) => ({
        ...cur,
        messages: [...(cur?.messages ?? []), { id: `tmp-${Date.now()}`, role: 'user', content }],
      }))
    }
    saveLastKey(keyId)
    const controller = new AbortController()
    abortRef.current = controller
    setBusy(true)
    setDraft({ role: 'assistant', content: '', tools: [], model })
    try {
      await streamSend(c.id, { content, key_id: keyId, model: model || null, regenerate }, controller.signal, (ev) => {
        if (ev.llmproxy_tool) {
          const t = ev.llmproxy_tool
          setDraft((d) => {
            const tools = [...d.tools]
            const i = tools.findIndex((x) => (x.id ?? x.name) === (t.id ?? t.name))
            if (i >= 0) tools[i] = t
            else tools.push(t)
            return { ...d, tools }
          })
        } else if (ev.error) {
          setDraft((d) => ({ ...d, error: ev.error.message || 'upstream error' }))
        } else if (ev.choices?.length) {
          const piece = ev.choices[0]?.delta?.content
          if (piece) setDraft((d) => ({ ...d, content: d.content + piece, model: ev.model || d.model }))
        }
      })
    } catch (e) {
      if (e.name !== 'AbortError') toast.error(e.message)
    } finally {
      abortRef.current = null
      setBusy(false)
      setDraft(null)
      // the server saved both messages; reload to get their ids and final state
      try {
        const fresh = await api.getConversation(c.id)
        setConv(fresh)
      } catch {
        /* keep what is on screen */
      }
      refreshList()
    }
  }

  const send = () => {
    const text = input.trim()
    if (!text || busy) return
    setInput('')
    run({ content: text })
  }

  const stop = () => abortRef.current?.abort()

  const regenerate = async () => {
    const msgs = conv?.messages ?? []
    const last = msgs[msgs.length - 1]
    if (!last || last.role !== 'assistant' || busy) return
    try {
      await api.deleteMessagesFrom(conv.id, last.id)
      setConv((c) => ({ ...c, messages: c.messages.slice(0, -1) }))
      run({ regenerate: true })
    } catch (e) {
      toast.error(e.message)
    }
  }

  const saveSystem = async () => {
    if (!conv || (conv.system_prompt ?? '') === systemText) return
    try {
      const c = await api.updateConversation(conv.id, { system_prompt: systemText })
      setConv((cur) => ({ ...cur, system_prompt: c.system_prompt }))
      toast.success('System prompt saved')
    } catch (e) {
      toast.error(e.message)
    }
  }

  const saveTitle = async (title) => {
    setEditingTitle(false)
    if (!conv || !title.trim() || title === conv.title) return
    try {
      await api.updateConversation(conv.id, { title })
      setConv((c) => ({ ...c, title }))
      refreshList()
    } catch (e) {
      toast.error(e.message)
    }
  }

  const askDelete = (c) =>
    setConfirm({
      title: `Delete “${c.title}”?`,
      message: 'The conversation and its messages are deleted for good.',
      run: async () => {
        await api.deleteConversation(c.id)
        if (conv?.id === c.id) setConv(null)
        refreshList()
      },
    })

  const onKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      send()
    }
  }

  // autosize the composer
  useEffect(() => {
    const el = inputRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 240)}px`
  }, [input])

  const messages = conv?.messages ?? []
  const lastIsAssistant = messages.length && messages[messages.length - 1].role === 'assistant'
  const height = fullscreen ? 'h-dvh' : 'h-[calc(100dvh-57px)] lg:h-dvh' // minus the mobile header

  const sidebarEl = (
    <aside
      className={`${sidebar ? 'flex' : 'hidden'} absolute inset-y-0 start-0 z-20 w-72 flex-col border-e border-slate-200 bg-white md:static md:flex md:w-64`}
    >
      <div className="flex items-center gap-2 border-b border-slate-100 p-3">
        <button
          type="button"
          onClick={newChat}
          className="flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <Svg d={PLUS} /> New chat
        </button>
      </div>
      <ul className="flex-1 overflow-y-auto p-2" style={CHAT_FONT}>
        {convs.map((c) => (
          <li key={c.id} className="group relative">
            <button
              type="button"
              onClick={() => openConv(c.id)}
              className={`w-full rounded-lg px-3 py-2 text-start text-sm ${
                conv?.id === c.id ? 'bg-blue-50 text-blue-800' : 'text-slate-700 hover:bg-slate-50'
              }`}
            >
              <span dir="auto" className="block truncate pe-6">
                {c.title}
              </span>
              <span className="block text-[11px] text-slate-400" dir="ltr">
                {formatRelative(c.updated_at)}
              </span>
            </button>
            <button
              type="button"
              title="Delete"
              onClick={() => askDelete(c)}
              className="absolute end-1.5 top-2 hidden rounded p-1 text-slate-400 group-hover:block hover:bg-red-50 hover:text-red-600"
            >
              <Svg d={TRASH} className="h-3.5 w-3.5" />
            </button>
          </li>
        ))}
        {!convs.length && <li className="px-3 py-6 text-center text-xs text-slate-400">No conversations yet</li>}
      </ul>
      {fullscreen && (
        <div className="flex items-center justify-between border-t border-slate-100 px-3 py-2 text-xs text-slate-500">
          <a href={`${window.location.protocol}//${window.location.hostname.replace(/^chat\./, 'llm-admin.')}`} className="hover:text-slate-800">
            Admin panel
          </a>
          {onLogout && (
            <button type="button" onClick={onLogout} className="hover:text-slate-800">
              Sign out
            </button>
          )}
        </div>
      )}
    </aside>
  )

  return (
    <div className={`relative flex ${height} overflow-hidden bg-slate-50`}>
      {sidebarEl}
      {sidebar && <div className="absolute inset-0 z-10 bg-slate-900/30 md:hidden" onClick={() => setSidebar(false)} />}

      <section className="flex min-w-0 flex-1 flex-col">
        {/* header */}
        <header className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-3 py-2">
          <button type="button" className="rounded p-1.5 text-slate-500 hover:bg-slate-100 md:hidden" onClick={() => setSidebar(true)} title="Conversations">
            <Svg d={MENU} className="h-5 w-5" />
          </button>
          <div className="min-w-0 flex-1" style={CHAT_FONT}>
            {editingTitle && conv ? (
              <input
                autoFocus
                dir="auto"
                defaultValue={conv.title}
                onBlur={(e) => saveTitle(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') e.target.blur()
                  if (e.key === 'Escape') setEditingTitle(false)
                }}
                className="w-full rounded border border-slate-300 px-2 py-1 text-sm"
              />
            ) : (
              <button
                type="button"
                dir="auto"
                onClick={() => conv && setEditingTitle(true)}
                className="block max-w-full truncate text-start text-sm font-semibold text-slate-900"
                title={conv ? 'Rename' : undefined}
              >
                {conv?.title ?? 'New chat'}
              </button>
            )}
          </div>
          <select
            value={keyId ?? ''}
            onChange={(e) => setKeyId(Number(e.target.value))}
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
            aria-label="API key"
            title="Runs as this API key: its models, tools and limits"
          >
            {!keys.length && <option value="">no active key</option>}
            {keys.map((k) => (
              <option key={k.id} value={k.id}>
                🔑 {k.name}
              </option>
            ))}
          </select>
          <select
            value={model}
            onChange={(e) => setModel(e.target.value)}
            className="max-w-44 rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-xs"
            aria-label="Model"
          >
            {keyModels.map((m) => {
              const info = options?.models.find((x) => x.id === m)
              return (
                <option key={m} value={m}>
                  {m}
                  {info?.external ? ' ↗' : ''}
                </option>
              )
            })}
          </select>
          <button
            type="button"
            onClick={() => setShowSystem((v) => !v)}
            className={`rounded-lg border px-2 py-1.5 text-xs ${
              conv?.system_prompt ? 'border-blue-300 bg-blue-50 text-blue-700' : 'border-slate-300 text-slate-600 hover:bg-slate-50'
            }`}
            title="System prompt for this conversation"
          >
            <Svg d={GEAR} className="h-4 w-4" />
          </button>
        </header>

        {showSystem && (
          <div className="border-b border-slate-200 bg-white px-4 py-3">
            <label className="text-xs font-medium text-slate-600" htmlFor="sys">
              System prompt (this conversation)
            </label>
            <textarea
              id="sys"
              dir="auto"
              rows={3}
              value={systemText}
              onChange={(e) => setSystemText(e.target.value)}
              onBlur={saveSystem}
              disabled={!conv}
              placeholder={conv ? 'e.g. You are my English tutor. Explain briefly in Persian.' : 'Start or open a conversation first'}
              style={CHAT_FONT}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        )}

        {/* messages */}
        <div className="flex-1 overflow-y-auto" style={CHAT_FONT}>
          <div className="mx-auto max-w-3xl space-y-5 px-4 py-6">
            {!messages.length && !draft && (
              <div className="py-16 text-center text-slate-400">
                <p className="text-lg font-medium text-slate-500">چی می‌خوای بپرسی؟</p>
                <p className="mt-1 text-sm" dir="ltr">
                  {key ? (
                    <>
                      Running as <span className="font-mono">{key.name}</span>
                      {key.tools === null ? ' · all server tools' : key.tools?.length ? ` · tools: ${key.tools.join(', ')}` : ' · no server tools'}
                    </>
                  ) : (
                    'Create an API key in the admin panel to start chatting.'
                  )}
                </p>
              </div>
            )}
            {messages.map((m, i) =>
              m.role === 'user' ? (
                <UserMessage key={m.id} m={m} />
              ) : (
                <AssistantMessage
                  key={m.id}
                  m={m}
                  onRegenerate={!busy && lastIsAssistant && i === messages.length - 1 ? regenerate : null}
                />
              ),
            )}
            {draft && <AssistantMessage m={draft} streaming />}
            <div ref={bottomRef} />
          </div>
        </div>

        {/* composer */}
        <div className="border-t border-slate-200 bg-white px-3 py-3">
          <div className="mx-auto flex max-w-3xl items-end gap-2">
            <textarea
              ref={inputRef}
              dir="auto"
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder="پیامت رو بنویس…"
              title="Enter: send · Shift+Enter: new line"
              style={CHAT_FONT}
              className="max-h-60 min-h-[44px] flex-1 resize-none rounded-xl border border-slate-300 px-3.5 py-2.5 text-[15px] leading-6 focus:border-blue-500 focus:ring-2 focus:ring-blue-100 focus:outline-none"
            />
            {busy ? (
              <button
                type="button"
                onClick={stop}
                title="Stop"
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-slate-800 text-white hover:bg-slate-700"
              >
                <Svg d={STOP} className="h-5 w-5" />
              </button>
            ) : (
              <button
                type="button"
                onClick={send}
                disabled={!input.trim() || !keyId}
                title="Send"
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-40"
              >
                <Svg d={SEND} className="h-5 w-5 rtl:-scale-x-100" />
              </button>
            )}
          </div>
        </div>
      </section>

      <ConfirmDialog
        open={Boolean(confirm)}
        title={confirm?.title}
        message={confirm?.message}
        confirmLabel="Delete"
        onConfirm={async () => {
          try {
            await confirm.run()
          } catch (e) {
            toast.error(e.message)
          }
          setConfirm(null)
        }}
        onCancel={() => setConfirm(null)}
      />
    </div>
  )
}
