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
