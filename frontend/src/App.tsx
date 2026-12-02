import { FormEvent, useRef, useState } from 'react'

type Message = { role: 'user' | 'assistant'; text: string }
// In the packaged app, use the same origin as FastAPI. During Vite development,
// the UI runs on 5173 and calls the backend on 8000.
const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://localhost:8000' : '')
const API_KEY = import.meta.env.VITE_CHAT_API_KEY || 'dev-chat-key'

export default function App() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const controller = useRef<AbortController | null>(null)
  const lastPrompt = useRef('')

  async function send(prompt: string) {
    if (!prompt.trim() || busy) return
    lastPrompt.current = prompt
    setInput('')
    setError('')
    setBusy(true)
    setMessages(current => [...current, { role: 'user', text: prompt }, { role: 'assistant', text: '' }])
    const abort = new AbortController()
    controller.current = abort
    try {
      const response = await fetch(`${API}/chat`, {
        method: 'POST', signal: abort.signal,
        headers: { 'Content-Type': 'application/json', 'X-API-Key': API_KEY },
        body: JSON.stringify({ message: prompt }),
      })
      if (!response.ok) {
        const detail = await response.json().catch(() => ({}))
        throw new Error(detail.detail || `Request failed (${response.status})`)
      }
      if (!response.body) throw new Error('Streaming is not available in this browser.')
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const blocks = buffer.split('\n\n')
        buffer = blocks.pop() || ''
        for (const block of blocks) {
          const event = block.match(/^event: (\w+)/m)?.[1]
          const data = block.match(/^data: (.+)$/m)?.[1]
          if (!data) continue
          const parsed = JSON.parse(data)
          if (event === 'token') setMessages(current => current.map((item, index) => index === current.length - 1 ? { ...item, text: item.text + parsed.text } : item))
          if (event === 'error') throw new Error(parsed.message || 'The model could not complete this reply.')
        }
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setMessages(current => current.map((item, index) => index === current.length - 1 && item.role === 'assistant' ? { ...item, text: item.text || 'Generation cancelled.' } : item))
      } else setError(err instanceof Error ? err.message : 'Something went wrong.')
    } finally {
      controller.current = null
      setBusy(false)
    }
  }

  function submit(event: FormEvent) { event.preventDefault(); void send(input) }

  return <main className="shell">
    <aside className="rail"><div className="brand-mark">S<span>·</span></div><div className="rail-bottom"><span className="online-dot"/> LOCAL DEMO</div></aside>
    <section className="workspace">
      <header><div><div className="eyebrow">PLAYGROUND <span> / </span> CHAT</div><h1>A conversation<br/>in motion.</h1></div><div className="model-chip"><span className="pulse"/> STREAMING <b>●</b> SSE</div></header>
      <div className="chat-area">
        {messages.length === 0 ? <div className="welcome"><div className="welcome-icon">↗</div><p className="eyebrow">A LITTLE DEMO</p><h2>Ideas, one token<br/>at a time.</h2><p className="sub">Ask something and watch the answer arrive live.</p><button className="suggestion" onClick={() => setInput('Explain how streaming responses work')}>“Explain how streaming responses work” <span>↗</span></button></div> : <div className="messages">{messages.map((message, index) => <article className={`message ${message.role}`} key={index}><div className="avatar">{message.role === 'user' ? 'Y' : 'S'}</div><div><div className="message-label">{message.role === 'user' ? 'YOU' : 'STREAMLINE'}{message.role === 'assistant' && busy && index === messages.length - 1 && <i className="typing"/>}</div><p>{message.text || (busy && index === messages.length - 1 ? <span className="dots">···</span> : '')}</p></div></article>)}</div>}
      </div>
      <div className="composer-wrap">
        {error && <div className="error">{error}<button onClick={() => void send(lastPrompt.current)}>Retry ↻</button></div>}
        <form className="composer" onSubmit={submit}><textarea value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send(input) } }} placeholder="Write a message…" maxLength={4000} disabled={busy} rows={2}/><div className="composer-foot"><span>SHIFT + ENTER FOR A NEW LINE</span>{busy ? <button type="button" className="cancel" onClick={() => controller.current?.abort()}>■ &nbsp; Stop generating</button> : <button className="send" disabled={!input.trim()}>Send <span>↗</span></button>}</div></form>
        <footer><span>BUILT TO STREAM.</span><span>FASTAPI <i>·</i> REACT <i>·</i> SSE</span></footer>
      </div>
    </section>
  </main>
}
