import { afterEach, describe, expect, it, vi } from 'vitest'
import { createSpeechRecognition, speechRecognitionSupported } from './stt'

class MockRecognition {
  lang = ''
  interimResults = false
  continuous = false
  onresult: ((event: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null = null
  onerror: ((event: { error: string }) => void) | null = null
  onend: (() => void) | null = null
  start = vi.fn()
  stop = vi.fn()
  abort = vi.fn()
}

let recognitions: MockRecognition[] = []

class RecordingRecognition extends MockRecognition {
  constructor() {
    super()
    recognitions.push(this)
  }
}

describe('browser speech recognition', () => {
  afterEach(() => {
    delete (window as Window & { SpeechRecognition?: unknown }).SpeechRecognition
    recognitions = []
  })

  it('starts in Tamil and retries in English when Tamil is unavailable', () => {
    Object.defineProperty(window, 'SpeechRecognition', { configurable: true, value: RecordingRecognition })
    const onResult = vi.fn()
    const time = vi.spyOn(Date, 'now').mockReturnValue(0)
    const speech = createSpeechRecognition(onResult)
    speech.start()

    expect(speechRecognitionSupported()).toBe(true)
    expect(recognitions[0].lang).toBe('ta-IN')
    recognitions[0].onerror?.({ error: 'language-not-supported' })
    expect(recognitions[1].lang).toBe('en-IN')
    recognitions[1].onresult?.({ resultIndex: 0, results: [{ isFinal: true, 0: { transcript: '8mm' } }] })
    time.mockReturnValue(1200)
    recognitions[1].onend?.()

    expect(onResult).toHaveBeenCalledOnce()
    expect(onResult).toHaveBeenCalledWith({ text: '8mm' })
  })

  it('reports a short recording once and ignores a later end event', () => {
    Object.defineProperty(window, 'SpeechRecognition', { configurable: true, value: RecordingRecognition })
    const onResult = vi.fn()
    const time = vi.spyOn(Date, 'now').mockReturnValue(0)
    const speech = createSpeechRecognition(onResult)
    speech.start()
    time.mockReturnValue(500)
    recognitions[0].onend?.()
    recognitions[0].onend?.()

    expect(onResult).toHaveBeenCalledOnce()
    expect(onResult).toHaveBeenCalledWith({ text: '', error: 'Please speak for at least one second.' })
  })
})
