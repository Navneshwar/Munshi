import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { getMe } from '../api'
import { hasSession, initAuth, onSessionChange, sendLink, signOut } from '../auth'

type State = 'loading' | 'open' | 'login' | 'in' | 'error'

const RESEND_SECONDS = 60 // Supabase's free email allows only a few messages an hour
const friendly = (reason: unknown, fallback: string) => {
  const message = reason instanceof Error ? reason.message : fallback
  return /rate limit/i.test(message) ? 'Too many emails were sent just now. Wait a few minutes and try again.' : message
}

function Shell({ children }: { children: ReactNode }) {
  return <main className="login-shell"><div className="login-card">
    <div className="login-brand"><div className="brand-mark" aria-hidden="true">ம</div><div><h1>Munshi</h1><p>Your shop assistant</p></div></div>
    {children}
  </div></main>
}

export default function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>('loading')
  const [problem, setProblem] = useState('')
  const [email, setEmail] = useState('')
  const [sentTo, setSentTo] = useState('')
  const [wait, setWait] = useState(0)
  const [busy, setBusy] = useState(false)

  async function check() {
    // A signed-in person who is not in the shop is refused by the API; show that instead of a broken app.
    try { await getMe(); setProblem(''); setState('in') }
    catch (reason) { setProblem(friendly(reason, 'Could not check your account.')); setState('error') }
  }

  async function start() {
    setState('loading')
    try {
      if (!(await initAuth())) { setState('open'); return }
      if (await hasSession()) await check(); else setState('login')
    } catch (reason) { setProblem(friendly(reason, 'Could not reach Munshi.')); setState('error') }
  }

  useEffect(() => { void start() }, [])
  const listening = state === 'login' || state === 'in'
  useEffect(() => {
    if (!listening) return
    return onSessionChange(signedIn => { if (signedIn) void check(); else { setSentTo(''); setState('login') } })
  }, [listening])
  useEffect(() => {
    if (wait <= 0) return
    const timer = setTimeout(() => setWait(wait - 1), 1000)
    return () => clearTimeout(timer)
  }, [wait])

  async function send(event?: FormEvent) {
    event?.preventDefault()
    const address = (sentTo || email).trim()
    setBusy(true); setProblem('')
    try { await sendLink(address); setSentTo(address); setWait(RESEND_SECONDS) }
    catch (reason) { setProblem(friendly(reason, 'Could not send the email. Try again.')) }
    finally { setBusy(false) }
  }

  if (state === 'open' || state === 'in') return <>{children}</>
  if (state === 'loading') return <Shell><p className="login-note" role="status">Loading…</p></Shell>
  if (state === 'error') return <Shell>
    <p className="error-card" role="alert">{problem}</p>
    <button className="login-button" onClick={() => void start()}>Try again</button>
    <button className="login-link" onClick={() => void signOut().then(start)}>Sign out</button>
  </Shell>

  if (sentTo) return <Shell>
    <h2 className="login-title">Check your email</h2>
    <p className="login-note" role="status">We sent a sign-in link to <strong>{sentTo}</strong>. Open it on this device to come straight in.</p>
    <p className="login-hint">Nothing there? Look in spam.</p>
    {problem && <p className="error-card" role="alert">{problem}</p>}
    <button className="login-button" disabled={busy || wait > 0} onClick={() => void send()}>{wait > 0 ? `Send again in ${wait}s` : busy ? 'Sending…' : 'Send again'}</button>
    <button className="login-link" onClick={() => { setSentTo(''); setProblem('') }}>Use a different email</button>
  </Shell>

  return <Shell>
    <h2 className="login-title">Sign in</h2>
    <p className="login-note">Enter your email. We will send you a link, so there is no password to remember.</p>
    <form className="login-form" onSubmit={event => void send(event)}>
      <label htmlFor="login-email">Email</label>
      <input id="login-email" type="email" required autoFocus autoComplete="email" inputMode="email" placeholder="you@example.com" value={email} onChange={event => setEmail(event.target.value)} />
      {problem && <p className="error-card" role="alert">{problem}</p>}
      <button className="login-button" disabled={busy}>{busy ? 'Sending…' : 'Email me a sign-in link'}</button>
    </form>
  </Shell>
}
