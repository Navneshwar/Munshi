import { afterEach, expect, it, vi } from 'vitest'
import { speak } from './tts'
import { defaultVoicePrefs, saveVoicePrefs } from './prefs'

afterEach(() => vi.unstubAllGlobals())

it('speaks an English Ask response even when a Tamil voice is installed', async () => {
  let spoken: { text: string; lang?: string } | undefined
  vi.stubGlobal('SpeechSynthesisUtterance', class { text: string; onend?: () => void; constructor(text: string) { this.text = text } })
  vi.stubGlobal('speechSynthesis', { cancel: vi.fn(), getVoices: () => [{ lang: 'ta-IN' }, { lang: 'en-IN' }], speak: (utterance: { text: string; onend: () => void }) => { spoken = utterance; utterance.onend() } })
  await speak('', 'The price is 320 rupees.')
  expect(spoken?.text).toBe('The price is 320 rupees.')
  expect(spoken?.lang).toBe('en-IN')
})

it('waits for Chrome to load its voices before the first reply, so the Tamil voice is used', async () => {
  let spoken: { text: string; lang?: string } | undefined
  let voices: { lang: string }[] = []
  const listeners: (() => void)[] = []
  vi.stubGlobal('SpeechSynthesisUtterance', class { text: string; onend?: () => void; constructor(text: string) { this.text = text } })
  vi.stubGlobal('speechSynthesis', {
    cancel: vi.fn(), getVoices: () => voices,
    addEventListener: (_: string, listener: () => void) => listeners.push(listener), removeEventListener: vi.fn(),
    speak: (utterance: { text: string; onend: () => void }) => { spoken = utterance; utterance.onend() },
  })
  const done = speak('Showcase-la 2 irukku.', 'Showcase has 2.')
  voices = [{ lang: 'ta-IN' }, { lang: 'en-IN' }]
  listeners.forEach(listener => listener())
  await done
  expect(spoken?.text).toBe('Showcase-la 2 irukku.')
  expect(spoken?.lang).toBe('ta-IN')
})

it('plays the Sarvam voice when the server has it, and falls back to the browser voice on error', async () => {
  const { useServerVoice } = await import('./tts')
  let spoken: { text: string } | undefined
  vi.stubGlobal('SpeechSynthesisUtterance', class { text: string; onend?: () => void; constructor(text: string) { this.text = text } })
  vi.stubGlobal('speechSynthesis', { cancel: vi.fn(), getVoices: () => [{ lang: 'en-IN' }], speak: (utterance: { text: string; onend: () => void }) => { spoken = utterance; utterance.onend() } })
  const played: string[] = []
  vi.stubGlobal('Audio', class { src: string; onended?: () => void; constructor(src: string) { this.src = src } play() { played.push(this.src); this.onended?.(); return Promise.resolve() } pause() {} })
  vi.stubGlobal('URL', { ...URL, createObjectURL: () => 'blob:voice', revokeObjectURL: vi.fn() })
  const fetchMock = vi.fn().mockResolvedValueOnce({ ok: true, blob: () => Promise.resolve(new Blob(['mp3'])) }).mockResolvedValueOnce({ ok: false, status: 502 })
  vi.stubGlobal('fetch', fetchMock)
  useServerVoice(true)
  await speak('போன வாரம் விற்றோம்', 'Sold last week.')
  expect(played).toEqual(['blob:voice'])
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ text: 'போன வாரம் விற்றோம்', language: 'ta-IN' })
  await speak('', 'Sold last week.')
  expect(spoken?.text).toBe('Sold last week.')
  useServerVoice(false)
})

it('follows the voice choices saved in Settings: mute, English replies and speed', async () => {
  let spoken: { text: string; rate?: number } | undefined
  const speakMock = vi.fn((utterance: { text: string; onend: () => void }) => { spoken = utterance; utterance.onend() })
  vi.stubGlobal('SpeechSynthesisUtterance', class { text: string; onend?: () => void; constructor(text: string) { this.text = text } })
  vi.stubGlobal('speechSynthesis', { cancel: vi.fn(), getVoices: () => [{ lang: 'ta-IN' }, { lang: 'en-IN' }], speak: speakMock })
  saveVoicePrefs({ ...defaultVoicePrefs, speak: false })
  await speak('Sari', 'OK')
  expect(speakMock).not.toHaveBeenCalled()
  saveVoicePrefs({ ...defaultVoicePrefs, language: 'english', rate: 1.25 })
  await speak('Anju box godown-ku.', 'Move 5 boxes to the godown.')
  expect(spoken?.text).toBe('Move 5 boxes to the godown.')
  expect(spoken?.rate).toBe(1.25)
  localStorage.clear()
})
