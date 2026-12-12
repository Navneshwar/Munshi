import { afterEach, expect, it, vi } from 'vitest'
import { speak } from './tts'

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
