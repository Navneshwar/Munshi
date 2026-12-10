import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Settings from './Settings'

const mocks = vi.hoisted(() => ({ getHealth: vi.fn(), getSettings: vi.fn(), updateSettings: vi.fn(), loadSampleData: vi.fn() }))

vi.mock('../api', () => ({ getHealth: mocks.getHealth, getSettings: mocks.getSettings, updateSettings: mocks.updateSettings, loadSampleData: mocks.loadSampleData }))

describe('Settings', () => {
  beforeEach(() => {
    mocks.getHealth.mockReset().mockResolvedValue({ ok: true, keys: { openai: false, groq: true, local_ai: true, google_tts: false } })
    mocks.getSettings.mockReset().mockResolvedValue({ shop_name: '', phone: '', address: '', language: 'Tamil', units: { quantity: 'pcs' } })
    mocks.updateSettings.mockReset()
    mocks.loadSampleData.mockReset().mockResolvedValue({ status: 'loaded', loaded: true, counts: { items: 29, aliases: 40, customers: 4, suppliers: 2, requests: 3 } })
  })

  it('shows key status and confirms a successful sample load', async () => {
    render(<Settings onBack={() => {}} />)
    expect(await screen.findByText(/Gemini language model/)).toBeTruthy()
    expect(screen.getByText(/Configured and preferred for language parsing/)).toBeTruthy()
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
