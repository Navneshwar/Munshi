import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Settings from './Settings'
import { getVoicePrefs } from '../voice/prefs'

const mocks = vi.hoisted(() => ({ getHealth: vi.fn(), getSettings: vi.fn(), updateSettings: vi.fn(), loadSampleData: vi.fn() }))

vi.mock('../api', async importOriginal => ({ ...await importOriginal<typeof import('../api')>(), getHealth: mocks.getHealth, getSettings: mocks.getSettings, updateSettings: mocks.updateSettings, loadSampleData: mocks.loadSampleData }))

const settings = { shop_name: 'Murugan Hardware', phone: null, address: null, gstin: null, owner_whatsapp: null, default_reorder_level: 0, confirm_quantity_above: 50, language: 'Tamil', units: {} }

describe('Settings', () => {
  beforeEach(() => {
    localStorage.clear()
    mocks.getHealth.mockReset().mockResolvedValue({ ok: true, keys: { openai: false, groq: true, local_ai: true, google_tts: false, voice_stt_ready: false } })
    mocks.getSettings.mockReset().mockResolvedValue(settings)
    mocks.updateSettings.mockReset().mockImplementation(async (fields: object) => ({ ...settings, ...fields }))
    mocks.loadSampleData.mockReset().mockResolvedValue({ status: 'loaded', loaded: true, counts: { items: 29, aliases: 40, customers: 4, suppliers: 2, requests: 3 } })
  })

  it('shows plain service status and confirms a successful sample load', async () => {
    render(<Settings onBack={() => {}} />)
    expect(await screen.findByText(/Groq understands sentences/)).toBeTruthy()
    expect(screen.getByText(/Browser speech recognition. Typing always works/)).toBeTruthy()
    expect(screen.queryByText(/VOICE_STT_PROVIDER/)).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Load sample shop' }))

    await waitFor(() => expect(mocks.loadSampleData).toHaveBeenCalledOnce())
    expect((await screen.findByRole('status')).textContent).toContain('Sample shop loaded with 29 items.')
  })

  it('saves the shop profile and the shop rules', async () => {
    render(<Settings onBack={() => {}} />)
    fireEvent.change(await screen.findByLabelText('GSTIN (optional)'), { target: { value: '33ABCDE1234F1Z5' } })
    fireEvent.change(screen.getByLabelText('Your WhatsApp number'), { target: { value: '919840012345' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save shop profile' }))
    await waitFor(() => expect(mocks.updateSettings).toHaveBeenCalledWith({ shop_name: 'Murugan Hardware', phone: null, address: null, gstin: '33ABCDE1234F1Z5', owner_whatsapp: '919840012345' }))

    fireEvent.change(screen.getByLabelText('Ask again when a quantity is above'), { target: { value: '20' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save shop rules' }))
    await waitFor(() => expect(mocks.updateSettings).toHaveBeenLastCalledWith({ default_reorder_level: 0, confirm_quantity_above: 20 }))
    expect((await screen.findByRole('status')).textContent).toContain('Shop rules saved.')
  })

  it('keeps voice choices on this phone', async () => {
    render(<Settings onBack={() => {}} />)
    fireEvent.click(await screen.findByLabelText('Speak replies out loud'))
    fireEvent.click(screen.getByRole('button', { name: 'English' }))
    fireEvent.click(screen.getByRole('button', { name: 'Slow' }))
    expect(getVoicePrefs()).toMatchObject({ speak: false, language: 'english', rate: 0.75 })
  })

  it('shows service status errors with a retry action', async () => {
    mocks.getHealth.mockReset().mockRejectedValueOnce(new Error('Service unavailable'))
    render(<Settings onBack={() => {}} />)

    expect((await screen.findByRole('alert')).textContent).toContain('Service unavailable')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy()
  })
})
