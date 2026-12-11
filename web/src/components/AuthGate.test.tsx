import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AuthGate from './AuthGate'

const auth = vi.hoisted(() => ({
  initAuth: vi.fn(), hasSession: vi.fn(), onSessionChange: vi.fn(() => () => {}), sendLink: vi.fn(), signOut: vi.fn(),
}))
vi.mock('../auth', () => auth)
vi.mock('../api', () => ({ getMe: vi.fn().mockResolvedValue({ auth: true, role: 'owner', email: 'a@x.com' }) }))

describe('AuthGate', () => {
  beforeEach(() => { vi.clearAllMocks(); auth.hasSession.mockResolvedValue(false); auth.sendLink.mockResolvedValue(undefined) })

  it('shows the app straight away when login is off', async () => {
    auth.initAuth.mockResolvedValue(false)
    render(<AuthGate><p>the app</p></AuthGate>)
    expect(await screen.findByText('the app')).toBeTruthy()
  })

  it('asks for an email, then says where the link was sent', async () => {
    auth.initAuth.mockResolvedValue(true)
    render(<AuthGate><p>the app</p></AuthGate>)
    fireEvent.change(await screen.findByLabelText('Email'), { target: { value: ' owner@x.com ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Email me a sign-in link' }))
    expect(await screen.findByText('Check your email')).toBeTruthy()
    expect(auth.sendLink).toHaveBeenCalledWith('owner@x.com')
    expect(screen.queryByText('the app')).toBeNull()
  })

  it('shows a friendly message when the email limit is hit', async () => {
    auth.initAuth.mockResolvedValue(true)
    auth.sendLink.mockRejectedValue(new Error('email rate limit exceeded'))
    render(<AuthGate><p>the app</p></AuthGate>)
    fireEvent.change(await screen.findByLabelText('Email'), { target: { value: 'a@x.com' } })
    fireEvent.click(screen.getByRole('button', { name: 'Email me a sign-in link' }))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('Too many emails'))
  })
})
