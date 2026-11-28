import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Settings from './Settings'

const mocks = vi.hoisted(() => ({ getHealth: vi.fn(), loadSampleData: vi.fn() }))

vi.mock('../api', () => ({ getHealth: mocks.getHealth, loadSampleData: mocks.loadSampleData }))

describe('Settings', () => {
  beforeEach(() => {
    mocks.getHealth.mockReset().mockResolvedValue({ ok: true, keys: { openai: false, groq: true, local_ai: true, google_tts: false } })
    mocks.loadSampleData.mockReset().mockResolvedValue({ loaded: true, items: 29 })
  })

  it('shows key status and confirms a successful sample load', async () => {
    render(<Settings onBack={() => {}} />)
    expect(await screen.findByText(/API key is not set/)).toBeTruthy()
    expect(screen.getByText(/Groq key is set/)).toBeTruthy()
    expect(screen.getByText(/Local model is ready/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Load sample shop' }))

    await waitFor(() => expect(mocks.loadSampleData).toHaveBeenCalledOnce())
    expect((await screen.findByRole('status')).textContent).toContain('Sample shop loaded with 29 items.')
  })

  it('shows service status errors with a retry action', async () => {
    mocks.getHealth.mockReset().mockRejectedValueOnce(new Error('Service unavailable'))
    render(<Settings onBack={() => {}} />)

    expect((await screen.findByRole('alert')).textContent).toContain('Service unavailable')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy()
  })
})
