import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AuthGate from './AuthGate'

const auth = vi.hoisted(() => ({
  initAuth: vi.fn(), hasSession: vi.fn(), onSessionChange: vi.fn(() => () => {}), sendLink: vi.fn(), signOut: vi.fn(),
  signInPassword: vi.fn(), signUpPassword: vi.fn(), resendConfirmation: vi.fn(), sendReset: vi.fn(), updatePassword: vi.fn(),
}))
vi.mock('../auth', () => auth)
vi.mock('../api', () => ({ getMe: vi.fn().mockResolvedValue({ auth: true, role: 'owner', email: 'a@x.com' }) }))

// Signed-out visitors see the landing page first; its "I already have an account" button opens the sign-in form.
const openSignIn = async () => {
  render(<AuthGate><p>the app</p></AuthGate>)
  fireEvent.click(await screen.findByRole('button', { name: 'I already have an account' }))
}
const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })

describe('AuthGate', () => {
  beforeEach(() => {
    vi.clearAllMocks(); auth.initAuth.mockResolvedValue(true); auth.hasSession.mockResolvedValue(false)
    for (const fn of [auth.sendLink, auth.signInPassword, auth.signUpPassword, auth.sendReset]) fn.mockResolvedValue(undefined)
  })

  it('shows the app straight away when login is off', async () => {
    auth.initAuth.mockResolvedValue(false)
    render(<AuthGate><p>the app</p></AuthGate>)
    expect(await screen.findByText('the app')).toBeTruthy()
  })

  it('shows the landing page before the sign-in form, and its buttons open sign-in or sign-up', async () => {
    render(<AuthGate><p>the app</p></AuthGate>)
    expect(await screen.findByRole('heading', { name: 'Say it at the counter. Munshi writes it down.' })).toBeTruthy()
    expect(screen.queryByLabelText('Email')).toBeNull()
    fireEvent.click(screen.getAllByRole('button', { name: 'Create a free account' })[0])
    expect(await screen.findByText('Create your account')).toBeTruthy()
  })

  it('the landing Sign in button opens the password form', async () => {
    render(<AuthGate><p>the app</p></AuthGate>)
    fireEvent.click((await screen.findAllByRole('button', { name: 'Sign in' }))[0])
    expect(await screen.findByText('Welcome back')).toBeTruthy()
  })

  it('Back to home page returns from the sign-in form to the landing page', async () => {
    await openSignIn()
    fireEvent.click(await screen.findByRole('button', { name: 'Back to home page' }))
    expect(await screen.findByRole('heading', { name: 'Say it at the counter. Munshi writes it down.' })).toBeTruthy()
  })

  it('signs in with email and password', async () => {
    await openSignIn()
    await screen.findByText('Welcome back')
    type('Email', ' owner@x.com '); type('Password', 'hunter2hunter2')
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(auth.signInPassword).toHaveBeenCalledWith('owner@x.com', 'hunter2hunter2'))
  })

  it('explains a wrong password in plain words', async () => {
    auth.signInPassword.mockRejectedValue(new Error('Invalid login credentials'))
    await openSignIn()
    await screen.findByText('Welcome back')
    type('Email', 'a@x.com'); type('Password', 'wrongwrong')
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toBe('That email and password do not match.'))
  })

  it('sends a sign-in link from the email link tab', async () => {
    await openSignIn()
    fireEvent.click(await screen.findByRole('tab', { name: 'Email link' }))
    type('Email', 'owner@x.com')
    fireEvent.click(screen.getByRole('button', { name: 'Email me a link' }))
    expect(await screen.findByText('Check your email')).toBeTruthy()
    expect(auth.sendLink).toHaveBeenCalledWith('owner@x.com')
    expect(screen.queryByText('the app')).toBeNull()
  })

  it('creates an account only with a long enough password, then asks to confirm the email', async () => {
    await openSignIn()
    fireEvent.click(await screen.findByRole('button', { name: 'Create an account' }))
    type('Email', 'new@x.com'); type('Password', 'short')
    fireEvent.submit(screen.getByRole('button', { name: 'Create account' }).closest('form')!)
    expect(auth.signUpPassword).not.toHaveBeenCalled()
    type('Password', 'long-enough-password')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('Confirm your email')).toBeTruthy()
    expect(auth.signUpPassword).toHaveBeenCalledWith('new@x.com', 'long-enough-password')
  })

  it('shows a friendly message when the email limit is hit', async () => {
    auth.sendReset.mockRejectedValue(new Error('email rate limit exceeded'))
    await openSignIn()
    fireEvent.click(await screen.findByRole('button', { name: 'Forgot password?' }))
    type('Email', 'a@x.com')
    fireEvent.click(screen.getByRole('button', { name: 'Email me a reset link' }))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('Too many emails'))
  })

  it('ignores the INITIAL_SESSION event Supabase sends on subscribe, so clicks are not undone', async () => {
    auth.onSessionChange.mockImplementation(((callback: (event: string, signedIn: boolean) => void) => { callback('INITIAL_SESSION', false); return () => {} }) as never)
    await openSignIn()
    fireEvent.click(await screen.findByRole('tab', { name: 'Email link' }))
    await new Promise(resolve => setTimeout(resolve, 20))
    expect(screen.getByRole('tab', { name: 'Email link' }).getAttribute('aria-selected')).toBe('true')
    fireEvent.click(screen.getByRole('tab', { name: 'Password' }))
    fireEvent.click(screen.getByRole('button', { name: 'Create an account' }))
    await new Promise(resolve => setTimeout(resolve, 20))
    expect(screen.getByText('Create your account')).toBeTruthy()
  })

  it('enters the app on SIGNED_IN and returns to the login on SIGNED_OUT', async () => {
    let fire: (event: string, signedIn: boolean) => void = () => {}
    auth.onSessionChange.mockImplementation(((callback: typeof fire) => { fire = callback; return () => {} }) as never)
    await openSignIn()
    await screen.findByText('Welcome back')
    await act(async () => { fire('SIGNED_IN', true) })
    expect(await screen.findByText('the app')).toBeTruthy()
    await act(async () => { fire('SIGNED_OUT', false) })
    expect(await screen.findByText('Welcome back')).toBeTruthy()
  })

  it('Show and Hide toggle the password field', async () => {
    await openSignIn()
    await screen.findByText('Welcome back')
    const field = screen.getByLabelText('Password') as HTMLInputElement
    expect(field.type).toBe('password')
    fireEvent.click(screen.getByRole('button', { name: 'Show' }))
    expect(field.type).toBe('text')
    fireEvent.click(screen.getByRole('button', { name: 'Hide' }))
    expect(field.type).toBe('password')
  })

  it('moves between tabs and back links', async () => {
    await openSignIn()
    fireEvent.click(await screen.findByRole('tab', { name: 'Email link' }))
    expect(screen.queryByLabelText('Password')).toBeNull()
    fireEvent.click(screen.getByRole('tab', { name: 'Password' }))
    fireEvent.click(screen.getByRole('button', { name: 'Forgot password?' }))
    expect(screen.getByText('Reset your password')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Back to sign in' }))
    fireEvent.click(screen.getByRole('button', { name: 'Create an account' }))
    expect(screen.getByText('Create your account')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Back to sign in' }))
    expect(screen.getByText('Welcome back')).toBeTruthy()
  })

  it('Send again waits 60 seconds, and Use a different email returns to the form', async () => {
    await openSignIn()
    fireEvent.click(await screen.findByRole('button', { name: 'Forgot password?' }))
    type('Email', 'a@x.com')
    fireEvent.click(screen.getByRole('button', { name: 'Email me a reset link' }))
    const again = await screen.findByRole('button', { name: /Send again in \d+s/ }) as HTMLButtonElement
    expect(again.disabled).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Use a different email' }))
    expect(await screen.findByText('Welcome back')).toBeTruthy()
  })

  it('resends the confirmation email for a new account', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    await openSignIn()
    fireEvent.click(await screen.findByRole('button', { name: 'Create an account' }))
    type('Email', 'new@x.com'); type('Password', 'long-enough-password')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
    await screen.findByText('Confirm your email')
    for (let i = 0; i < 61; i++) await act(async () => { await vi.advanceTimersByTimeAsync(1000) })
    fireEvent.click(await screen.findByRole('button', { name: 'Send again' }))
    await waitFor(() => expect(auth.resendConfirmation).toHaveBeenCalledWith('new@x.com'))
    vi.useRealTimers()
  })

  it('saves a new password from a reset link, then enters the app', async () => {
    window.location.hash = '#access_token=t&type=recovery'
    auth.hasSession.mockResolvedValue(true)
    auth.updatePassword.mockResolvedValue(undefined)
    render(<AuthGate><p>the app</p></AuthGate>)
    await screen.findByText('Set a new password')
    expect(screen.queryByLabelText('Email')).toBeNull()
    type('New password', 'brand-new-password')
    fireEvent.click(screen.getByRole('button', { name: 'Save password' }))
    await waitFor(() => expect(auth.updatePassword).toHaveBeenCalledWith('brand-new-password'))
    expect(await screen.findByText('the app')).toBeTruthy()
    window.location.hash = ''
  })

  it('the error screen offers Try again and Sign out', async () => {
    auth.hasSession.mockResolvedValue(true)
    const api = await import('../api')
    vi.mocked(api.getMe).mockRejectedValueOnce(new Error('This account is not part of the shop. Ask the owner to invite your email.'))
    render(<AuthGate><p>the app</p></AuthGate>)
    expect(await screen.findByText(/not part of the shop/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('the app')).toBeTruthy()
  })

  it('Sign out on the error screen signs out', async () => {
    auth.hasSession.mockResolvedValue(true)
    auth.signOut.mockResolvedValue(undefined)
    const api = await import('../api')
    vi.mocked(api.getMe).mockRejectedValueOnce(new Error('nope'))
    render(<AuthGate><p>the app</p></AuthGate>)
    fireEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
    await waitFor(() => expect(auth.signOut).toHaveBeenCalled())
  })
})
