import { afterEach, describe, expect, it, vi } from 'vitest'
import { createAudioTranscription, createSpeechRecognition, speechRecognitionSupported } from './stt'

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
    delete (window as Window & { MediaRecorder?: unknown }).MediaRecorder
    Reflect.deleteProperty(navigator, 'mediaDevices')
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
    expect(onResult).toHaveBeenCalledWith({ text: '', error: 'Please speak for at least one second.', reason: 'unclear' })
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

  it('uses MediaRecorder transcription when browser speech recognition is unavailable', async () => {
    const track = { stop: vi.fn() }
    const stream = { getTracks: () => [track] } as unknown as MediaStream
    const getUserMedia = vi.fn().mockResolvedValue(stream)
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia } })
    class MockRecorder {
      state = 'inactive'
      mimeType = 'audio/webm'
      ondataavailable: ((event: { data: Blob }) => void) | null = null
      onerror: (() => void) | null = null
      onstop: (() => void) | null = null
      constructor(_stream: MediaStream) {}
      start() { this.state = 'recording' }
      stop() {
        this.state = 'inactive'
        this.ondataavailable?.({ data: new Blob(['audio'], { type: this.mimeType }) })
        this.onstop?.()
      }
    }
    Object.defineProperty(window, 'MediaRecorder', { configurable: true, value: MockRecorder })
    const transcribe = vi.fn().mockResolvedValue({ text: 'Anchor bolt evlo?' })
    const onResult = vi.fn()
    const time = vi.spyOn(Date, 'now').mockReturnValue(0)
    const speech = createAudioTranscription(onResult, transcribe)
    speech.start()
    await vi.waitFor(() => expect(getUserMedia).toHaveBeenCalledOnce())
    await Promise.resolve()
    time.mockReturnValue(1200)
    speech.stop()
    await vi.waitFor(() => expect(onResult).toHaveBeenCalledWith({ text: 'Anchor bolt evlo?' }))

    expect(speech.supported).toBe(true)
    expect(transcribe).toHaveBeenCalledOnce()
    expect(track.stop).toHaveBeenCalledOnce()
    time.mockRestore()
  })

  it('reports a denied microphone request and releases the stream', async () => {
    const getUserMedia = vi.fn().mockRejectedValue(new DOMException('', 'NotAllowedError'))
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia } })
    Object.defineProperty(window, 'MediaRecorder', { configurable: true, value: class {} })
    const onResult = vi.fn()
    const speech = createAudioTranscription(onResult, vi.fn())
    speech.start()

    await vi.waitFor(() => expect(onResult).toHaveBeenCalledOnce())
    expect(onResult).toHaveBeenCalledWith({ text: '', error: 'Microphone permission was denied. Allow microphone access and try again.', reason: 'mic' })
  })

  it('catches MediaRecorder startup failures without leaving the mic open', async () => {
    const track = { stop: vi.fn() }
    const stream = { getTracks: () => [track] } as unknown as MediaStream
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn().mockResolvedValue(stream) } })
    Object.defineProperty(window, 'MediaRecorder', { configurable: true, value: class { constructor() { throw new Error('unsupported codec') } } })
    const onResult = vi.fn()
    createAudioTranscription(onResult, vi.fn()).start()

    await vi.waitFor(() => expect(onResult).toHaveBeenCalledOnce())
    expect(onResult).toHaveBeenCalledWith({ text: '', error: 'Audio recording is unavailable in this browser. Use Type instead.', reason: 'mic' })
    expect(track.stop).toHaveBeenCalledOnce()
  })

  it('does not send an empty audio blob to the transcription service', async () => {
    const stream = { getTracks: () => [{ stop: vi.fn() }] } as unknown as MediaStream
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn().mockResolvedValue(stream) } })
    class EmptyRecorder {
      state = 'inactive'
      mimeType = 'audio/webm'
      ondataavailable: ((event: { data: Blob }) => void) | null = null
      onerror: (() => void) | null = null
      onstop: (() => void) | null = null
      constructor(_stream: MediaStream) {}
      start() { this.state = 'recording' }
      stop() { this.state = 'inactive'; this.onstop?.() }
    }
    Object.defineProperty(window, 'MediaRecorder', { configurable: true, value: EmptyRecorder })
    const transcribe = vi.fn()
    const onResult = vi.fn()
    const time = vi.spyOn(Date, 'now').mockReturnValue(0)
    const speech = createAudioTranscription(onResult, transcribe)
    speech.start()
    await vi.waitFor(() => expect(navigator.mediaDevices.getUserMedia).toHaveBeenCalledOnce())
    await Promise.resolve()
    time.mockReturnValue(1200)
    speech.stop()

    expect(onResult).toHaveBeenCalledWith({ text: '', error: 'No audio was captured. Please try again.', reason: 'unclear' })
    expect(transcribe).not.toHaveBeenCalled()
    time.mockRestore()
  })
})
describe('long recordings', () => {
  it('records in 25-second pieces, transcribes each, and sends one joined sentence', async () => {
    vi.useFakeTimers()
    const stream = { getTracks: () => [{ stop: vi.fn() }] } as unknown as MediaStream
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn().mockResolvedValue(stream) } })
    class MockRecorder {
      state = 'inactive'; mimeType = 'audio/webm'
      ondataavailable: ((event: { data: Blob }) => void) | null = null
      onerror: (() => void) | null = null
      onstop: (() => void) | null = null
      start() { this.state = 'recording' }
      stop() { this.state = 'inactive'; this.ondataavailable?.({ data: new Blob(['audio']) }); this.onstop?.() }
    }
    Object.defineProperty(window, 'MediaRecorder', { configurable: true, value: MockRecorder })
    const transcribe = vi.fn().mockResolvedValueOnce({ text: '3 fan belt vithom.' }).mockResolvedValueOnce({ text: '2 GI clamp vithom.' })
    const onResult = vi.fn()
    const speech = createAudioTranscription(onResult, transcribe)
    speech.start()
    await vi.advanceTimersByTimeAsync(0)
    await vi.advanceTimersByTimeAsync(25_000) // first piece ends, second starts
    expect(transcribe).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(5_000)
    speech.stop()
    await vi.advanceTimersByTimeAsync(0)
    expect(transcribe).toHaveBeenCalledTimes(2)
    expect(onResult).toHaveBeenCalledWith({ text: '3 fan belt vithom. 2 GI clamp vithom.' })
    vi.useRealTimers()
  })
})
