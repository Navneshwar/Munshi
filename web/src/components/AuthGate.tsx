import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { getMe } from '../api'
import { hasSession, initAuth, onSessionChange, sendCode, signInWithGoogle, signOut, verifyCode } from '../auth'

type State = 'loading' | 'open' | 'login' | 'in' | 'error'

export default function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>('loading')
  const [problem, setProblem] = useState('')
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [codeSent, setCodeSent] = useState(false)
  const [busy, setBusy] = useState(false)

  async function check() {
    // A signed-in person who is not in the shop is refused by the API; show that instead of a broken app.
    try { await getMe(); setProblem(''); setState('in') }
    catch (reason) { setProblem(reason instanceof Error ? reason.message : 'Could not check your account.'); setState('error') }
  }

  async function start() {
    setState('loading')
    try {
      if (!(await initAuth())) { setState('open'); return }
      if (await hasSession()) await check(); else setState('login')
    } catch (reason) { setProblem(reason instanceof Error ? reason.message : 'Could not reach Munshi.'); setState('error') }
  }

  useEffect(() => { void start() }, [])
  const listening = state === 'login' || state === 'in'
  useEffect(() => {
    if (!listening) return
    return onSessionChange(signedIn => { if (signedIn) void check(); else { setCodeSent(false); setCode(''); setState('login') } })
  }, [listening])

  async function run(action: () => Promise<void>) {
    setBusy(true); setProblem('')
    try { await action() } catch (reason) { setProblem(reason instanceof Error ? reason.message : 'Something went wrong.') }
    finally { setBusy(false) }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void run(async () => {
      if (codeSent) await verifyCode(email.trim(), code.trim())
      else { await sendCode(email.trim()); setCodeSent(true) }
    })
  }

  if (state === 'open' || state === 'in') return <>{children}</>
  if (state === 'loading') return <section className="data-screen"><p className="status-card">Loading…</p></section>
  if (state === 'error') return <section className="data-screen"><p className="error-card" role="alert">{problem}</p>
    <button className="primary-action" onClick={() => void start()}>Try again</button>{' '}
    <button className="small-action" onClick={() => void signOut().then(start)}>Sign out</button></section>

  return <section className="data-screen"><div className="screen-heading"><div><span className="eyebrow">WELCOME</span><h2>Sign in to Munshi</h2></div></div>
    <button className="primary-action" disabled={busy} onClick={() => void run(signInWithGoogle)}>Continue with Google</button>
    <form className="receive-form contact-form" onSubmit={submit}>
      <label>Email<input type="email" required autoComplete="email" value={email} disabled={codeSent} onChange={event => setEmail(event.target.value)} /></label>
      {codeSent && <label>Code from your email<input inputMode="numeric" autoComplete="one-time-code" required value={code} onChange={event => setCode(event.target.value)} /></label>}
      <button className="primary-action" disabled={busy}>{busy ? 'Please wait…' : codeSent ? 'Sign in' : 'Email me a code'}</button>
      {codeSent && <button type="button" className="small-action" onClick={() => { setCodeSent(false); setCode('') }}>Use a different email</button>}
    </form>
    {problem && <p className="error-card" role="alert">{problem}</p>}
  </section>
}
