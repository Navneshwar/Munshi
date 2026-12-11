import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { getMe } from '../api'
import Landing from './Landing'
import {
  hasSession, initAuth, onSessionChange, resendConfirmation, sendLink, sendReset, signInPassword, signOut, signUpPassword, updatePassword,
} from '../auth'

type State = 'loading' | 'open' | 'login' | 'in' | 'error'
type View = 'password' | 'link' | 'create' | 'forgot' | 'reset'
type Sent = { to: string; kind: 'link' | 'confirm' | 'reset' }

const RESEND_SECONDS = 60 // Supabase's free email allows only a few messages an hour
const MIN_PASSWORD = 8

const friendly = (reason: unknown, fallback: string) => {
  const message = reason instanceof Error ? reason.message : fallback
  if (/rate limit/i.test(message)) return 'Too many emails were sent just now. Wait a few minutes and try again.'
  if (/invalid login/i.test(message)) return 'That email and password do not match.'
  if (/not confirmed/i.test(message)) return 'Open the confirmation email we sent you first, then sign in.'
  if (/at least|weak|short/i.test(message)) return `Use a password with at least ${MIN_PASSWORD} characters.`
  return message
}

const TITLES: Record<View, string> = {
  password: 'Welcome back', link: 'Sign in with a link', create: 'Create your account', forgot: 'Reset your password', reset: 'Set a new password',
}

function Shell({ children }: { children: ReactNode }) {
  return <main className="login-page">
    <section className="login-hero" aria-label="About Munshi">
      <div className="login-brand"><img className="brand-logo" src="/logo.png" alt="" /><span className="login-name">Munshi</span></div>
      <div className="login-chat" aria-hidden="true">
        <p className="chat-said">Anchor bolt 10 mm illa.</p>
        <p className="chat-reply">Noted. I will remind you when it arrives, so the sale is not lost.</p>
      </div>
      <p className="login-pitch">Say it at the counter. Munshi keeps the stock, the bills and the callbacks.</p>
    </section>
    <section className="login-sheet">{children}</section>
  </main>
}

export default function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>('loading')
  const [view, setView] = useState<View>('password')
  const [problem, setProblem] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [reveal, setReveal] = useState(false)
  const [sent, setSent] = useState<Sent | null>(null)
  const [wait, setWait] = useState(0)
  const [busy, setBusy] = useState(false)
  const [landing, setLanding] = useState(!/type=recovery/.test(window.location.hash))
  const viewRef = useRef(view)
  viewRef.current = view

  async function check() {
    // A signed-in person who is not in the shop is refused by the API; show that instead of a broken app.
    try { await getMe(); setProblem(''); setState('in') }
    catch (reason) { setProblem(friendly(reason, 'Could not check your account.')); setState('error') }
  }

  async function start() {
    // The reset email lands here already signed in; ask for the new password before entering the app.
    const recovering = /type=recovery/.test(window.location.hash)
    setState('loading')
    try {
      if (!(await initAuth())) { setState('open'); return }
      if (recovering && await hasSession()) { setView('reset'); setState('login') }
      else if (await hasSession()) await check()
      else setState('login')
    } catch (reason) { setProblem(friendly(reason, 'Could not reach Munshi.')); setState('error') }
  }

  useEffect(() => { void start() }, [])
  const listening = state === 'login' || state === 'in'
  useEffect(() => {
    if (!listening) return
    // Only real sign-in and sign-out events count; the first INITIAL_SESSION event must not reset the screen.
    return onSessionChange((event, signedIn) => {
      if (event === 'SIGNED_OUT') { setSent(null); setPassword(''); setView('password'); setState('login') }
      else if (event === 'SIGNED_IN' && signedIn && viewRef.current !== 'reset') void check()
    })
  }, [listening])
  useEffect(() => {
    if (wait <= 0) return
    const timer = setTimeout(() => setWait(wait - 1), 1000)
    return () => clearTimeout(timer)
  }, [wait])

  function go(next: View) { setView(next); setProblem(''); setSent(null); setPassword(''); setReveal(false) }

  async function run(action: () => Promise<void>, fallback: string) {
    setBusy(true); setProblem('')
    try { await action() } catch (reason) { setProblem(friendly(reason, fallback)) }
    finally { setBusy(false) }
  }

  const deliver = (kind: Sent['kind'], to: string) => run(async () => {
    if (kind === 'link') await sendLink(to)
    else if (kind === 'confirm') await resendConfirmation(to)
    else await sendReset(to)
    setSent({ to, kind }); setWait(RESEND_SECONDS)
  }, 'Could not send the email. Try again.')

  function submit(event: FormEvent) {
    event.preventDefault()
    const address = email.trim()
    if (view === 'password') void run(() => signInPassword(address, password), 'Could not sign in.')
    else if (view === 'link') void deliver('link', address)
    else if (view === 'forgot') void deliver('reset', address)
    else if (view === 'create') {
      if (password.length < MIN_PASSWORD) { setProblem(friendly(new Error('short'), '')); return }
      void run(async () => { await signUpPassword(address, password); setSent({ to: address, kind: 'confirm' }); setWait(RESEND_SECONDS) }, 'Could not create the account.')
    } else {
      if (password.length < MIN_PASSWORD) { setProblem(friendly(new Error('short'), '')); return }
      void run(async () => { await updatePassword(password); window.history.replaceState(null, '', window.location.pathname); setView('password'); await check() }, 'Could not save the password.')
    }
  }

  if (state === 'open' || state === 'in') return <>{children}</>
  if (state === 'loading') return <Shell><p className="login-lead" role="status">Loading…</p></Shell>
  if (state === 'error') return <Shell>
    <h2 className="login-title">We could not sign you in</h2>
    <p className="login-error" role="alert">{problem}</p>
    <button className="login-button" onClick={() => void start()}>Try again</button>
    <button className="login-link" onClick={() => void signOut().then(start)}>Sign out</button>
  </Shell>

  if (sent) {
    const copy = {
      link: ['Check your email', 'Open the sign-in link on this device and you are in.'],
      confirm: ['Confirm your email', 'Open the link we sent to finish creating your account.'],
      reset: ['Check your email', 'Open the link to choose a new password.'],
    }[sent.kind]
    return <Shell>
      <h2 className="login-title">{copy[0]}</h2>
      <p className="login-lead">We sent a message to <strong>{sent.to}</strong>. {copy[1]}</p>
      <p className="login-hint">Not there yet? Look in spam.</p>
      {problem && <p className="login-error" role="alert">{problem}</p>}
      <button className="login-button" disabled={busy || wait > 0} onClick={() => void deliver(sent.kind, sent.to)}>
        {wait > 0 ? `Send again in ${wait}s` : busy ? 'Sending…' : 'Send again'}
      </button>
      <button className="login-link" onClick={() => go(sent.kind === 'confirm' ? 'create' : 'password')}>Use a different email</button>
    </Shell>
  }

  if (landing && view !== 'reset') return <Landing onSignIn={() => { go('password'); setLanding(false) }} onCreate={() => { go('create'); setLanding(false) }} />

  const needsPassword = view === 'password' || view === 'create' || view === 'reset'
  const button = { password: 'Sign in', link: 'Email me a link', create: 'Create account', forgot: 'Email me a reset link', reset: 'Save password' }[view]
  return <Shell>
    <h2 className="login-title">{TITLES[view]}</h2>
    {(view === 'password' || view === 'link') && <div className="login-tabs" role="tablist">
      <button role="tab" aria-selected={view === 'password'} onClick={() => go('password')}>Password</button>
      <button role="tab" aria-selected={view === 'link'} onClick={() => go('link')}>Email link</button>
    </div>}
    {view === 'link' && <p className="login-lead">No password needed. We email you a link that signs you in.</p>}
    {view === 'forgot' && <p className="login-lead">Enter your email and we will send a link to choose a new password.</p>}
    <form className="login-form" onSubmit={submit}>
      {view !== 'reset' && <>
        <label htmlFor="login-email">Email</label>
        <input id="login-email" type="email" required autoComplete="email" inputMode="email" placeholder="you@example.com" value={email} onChange={event => setEmail(event.target.value)} />
      </>}
      {needsPassword && <>
        <label htmlFor="login-password">{view === 'reset' ? 'New password' : 'Password'}</label>
        <div className="login-password">
          <input id="login-password" type={reveal ? 'text' : 'password'} required minLength={view === 'password' ? undefined : MIN_PASSWORD} autoComplete={view === 'password' ? 'current-password' : 'new-password'} value={password} onChange={event => setPassword(event.target.value)} />
          <button type="button" className="login-show" aria-pressed={reveal} onClick={() => setReveal(!reveal)}>{reveal ? 'Hide' : 'Show'}</button>
        </div>
        {view !== 'password' && <p className="login-hint">At least {MIN_PASSWORD} characters.</p>}
      </>}
      {problem && <p className="login-error" role="alert">{problem}</p>}
      <button className="login-button" disabled={busy}>{busy ? 'Please wait…' : button}</button>
    </form>
    <div className="login-more">
      {view === 'password' && <>
        <button className="login-link" onClick={() => go('forgot')}>Forgot password?</button>
        <button className="login-link" onClick={() => go('create')}>Create an account</button>
      </>}
      {(view === 'create' || view === 'forgot') && <button className="login-link" onClick={() => go('password')}>Back to sign in</button>}
      {view !== 'reset' && <button className="login-link" onClick={() => { go('password'); setLanding(true) }}>Back to home page</button>}
    </div>
  </Shell>
}
