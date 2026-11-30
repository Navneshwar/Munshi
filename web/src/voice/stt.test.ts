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
    speech.stop()
    recognitions[1].onend?.()

    expect(onResult).toHaveBeenCalledOnce()
    expect(onResult).toHaveBeenCalledWith({ text: '8mm' })
  })

  it('asks Chrome for 3 guesses and passes the others along', () => {
    Object.defineProperty(window, 'SpeechRecognition', { configurable: true, value: RecordingRecognition })
    const onResult = vi.fn()
    const time = vi.spyOn(Date, 'now').mockReturnValue(0)
    const speech = createSpeechRecognition(onResult)
    speech.start()

    expect((recognitions[0] as MockRecognition & { maxAlternatives?: number }).maxAlternatives).toBe(3)
    const result = { isFinal: true, length: 3, 0: { transcript: 'hand belt 838' }, 1: { transcript: 'fan belt a38' }, 2: { transcript: 'hand belt 838' } }
    recognitions[0].onresult?.({ resultIndex: 0, results: [result] })
    time.mockReturnValue(1500)
    speech.stop()
    recognitions[0].onend?.()

    expect(onResult).toHaveBeenCalledWith({ text: 'hand belt 838', alternatives: ['fan belt a38'] })
  })

  it('exposes interim words while listening without submitting them', () => {
    Object.defineProperty(window, 'SpeechRecognition', { configurable: true, value: RecordingRecognition })
    const onResult = vi.fn()
    const onInterim = vi.fn()
    const speech = createSpeechRecognition(onResult, onInterim)
    speech.start()
    expect(recognitions[0].continuous).toBe(true)
    const interim = { isFinal: false, 0: { transcript: 'anchor bolt' } }
    recognitions[0].onresult?.({ resultIndex: 0, results: [interim] })

    expect(recognitions[0].interimResults).toBe(true)
    expect(onInterim).toHaveBeenCalledWith('anchor bolt')
    expect(onResult).not.toHaveBeenCalled()
  })

  it('reports a short recording once and ignores a later end event', () => {
    Object.defineProperty(window, 'SpeechRecognition', { configurable: true, value: RecordingRecognition })
    const onResult = vi.fn()
    const time = vi.spyOn(Date, 'now').mockReturnValue(0)
    const speech = createSpeechRecognition(onResult)
    speech.start()
    time.mockReturnValue(500)
    speech.stop()
    recognitions[0].onend?.()
    recognitions[0].onend?.()

    expect(onResult).toHaveBeenCalledOnce()
    expect(onResult).toHaveBeenCalledWith({ text: '', error: 'Please speak for at least one second.' })
  })

  it('keeps listening through silence until the owner stops the recording', () => {
    Object.defineProperty(window, 'SpeechRecognition', { configurable: true, value: RecordingRecognition })
    const onResult = vi.fn()
    const time = vi.spyOn(Date, 'now').mockReturnValue(0)
    const speech = createSpeechRecognition(onResult)
    speech.start()
    recognitions[0].onerror?.({ error: 'no-speech' })
    recognitions[0].onend?.()

    expect(onResult).not.toHaveBeenCalled()
    expect(recognitions).toHaveLength(2)
    expect(recognitions[1].start).toHaveBeenCalledOnce()

    recognitions[1].onresult?.({ resultIndex: 0, results: [{ isFinal: true, 0: { transcript: 'anchor bolt' } }] })
    time.mockReturnValue(1500)
    speech.stop()
    recognitions[1].onend?.()
    expect(onResult).toHaveBeenCalledWith({ text: 'anchor bolt' })
  })
})
