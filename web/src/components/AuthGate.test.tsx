import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AuthGate from './AuthGate'

const auth = vi.hoisted(() => ({
  initAuth: vi.fn(), hasSession: vi.fn(), onSessionChange: vi.fn(() => () => {}), sendLink: vi.fn(), signOut: vi.fn(),
  signInPassword: vi.fn(), signUpPassword: vi.fn(), resendConfirmation: vi.fn(), sendReset: vi.fn(), updatePassword: vi.fn(),
}))
vi.mock('../auth', () => auth)
vi.mock('../api', () => ({ getMe: vi.fn().mockResolvedValue({ auth: true, role: 'owner', email: 'a@x.com' }) }))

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

  it('signs in with email and password', async () => {
    render(<AuthGate><p>the app</p></AuthGate>)
    await screen.findByText('Welcome back')
    type('Email', ' owner@x.com '); type('Password', 'hunter2hunter2')
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(auth.signInPassword).toHaveBeenCalledWith('owner@x.com', 'hunter2hunter2'))
  })

  it('explains a wrong password in plain words', async () => {
    auth.signInPassword.mockRejectedValue(new Error('Invalid login credentials'))
    render(<AuthGate><p>the app</p></AuthGate>)
    await screen.findByText('Welcome back')
    type('Email', 'a@x.com'); type('Password', 'wrongwrong')
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toBe('That email and password do not match.'))
  })

  it('sends a sign-in link from the email link tab', async () => {
    render(<AuthGate><p>the app</p></AuthGate>)
    fireEvent.click(await screen.findByRole('tab', { name: 'Email link' }))
    type('Email', 'owner@x.com')
    fireEvent.click(screen.getByRole('button', { name: 'Email me a link' }))
    expect(await screen.findByText('Check your email')).toBeTruthy()
    expect(auth.sendLink).toHaveBeenCalledWith('owner@x.com')
    expect(screen.queryByText('the app')).toBeNull()
  })

  it('creates an account only with a long enough password, then asks to confirm the email', async () => {
    render(<AuthGate><p>the app</p></AuthGate>)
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
    render(<AuthGate><p>the app</p></AuthGate>)
    fireEvent.click(await screen.findByRole('button', { name: 'Forgot password?' }))
    type('Email', 'a@x.com')
    fireEvent.click(screen.getByRole('button', { name: 'Email me a reset link' }))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('Too many emails'))
  })
})
