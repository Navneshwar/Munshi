import { createAudioLevelMonitor } from './level'

// reason: 'unclear' = too short or nothing heard; 'server' = the speech service failed; 'mic' = no microphone access.
// cutOff: the 29-second limit stopped the recording, so the end of the sentence may be missing.
export type SpeechResult = { text: string; alternatives?: string[]; error?: string; reason?: 'unclear' | 'server' | 'mic'; cutOff?: boolean }
type RecognitionResult = { [index: number]: { transcript: string }; isFinal: boolean; length?: number }
type RecognitionEvent = { resultIndex: number; results: ArrayLike<RecognitionResult> }
type RecognitionError = { error: string }
type Recognition = {
  lang: string
  interimResults: boolean
  maxAlternatives: number
  continuous: boolean
  onresult: ((event: RecognitionEvent) => void) | null
  onerror: ((event: RecognitionError) => void) | null
  onend: (() => void) | null
  start(): void
  stop(): void
  abort(): void
}
type RecognitionConstructor = new () => Recognition
type SpeechWindow = Window & { SpeechRecognition?: RecognitionConstructor; webkitSpeechRecognition?: RecognitionConstructor }

export type SpeechRecognitionController = {
  start(): void
  stop(): void
  cancel(): void
  supported: boolean
}

export function createAudioTranscription(
  onResult: (result: SpeechResult) => void,
  transcribe: (audio: Blob) => Promise<{ text: string }>,
  onLevel?: (level: number) => void,
): SpeechRecognitionController {
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    return { supported: false, start() {}, stop() {}, cancel() {} }
  }

  let recorder: MediaRecorder | null = null
  let stream: MediaStream | null = null
  let chunks: BlobPart[] = []
  let audioMonitor: ReturnType<typeof createAudioLevelMonitor> | null = null
  let startedAt = 0
  let cancelled = false
  let stopped = false
  let finished = false
  let limitTimer = 0
  let cutOff = false
  // Sarvam takes about 30 s per request, so a long sentence is recorded in 25 s pieces, each
  // transcribed on its own and joined in order. Up to 4 pieces (about 100 s), then it stops.
  const PIECE_MS = 25_000
  const MAX_PIECES = 4
  let pieces: Promise<string>[] = []
  let rotating = false

  function stopTracks() {
    audioMonitor?.stop()
    audioMonitor = null
    stream?.getTracks().forEach(track => track.stop())
    stream = null
  }

  function fail(message: string, reason?: SpeechResult['reason']) {
    window.clearTimeout(limitTimer)
    stopTracks()
    if (cancelled || finished) return
    finished = true
    onResult({ text: '', error: message, reason })
  }

  function startPiece() {
    if (!stream) return
    chunks = []
    let piece: MediaRecorder
    try { piece = new MediaRecorder(stream) }
    catch { return fail('Audio recording is unavailable in this browser. Use Type instead.', 'mic') }
    recorder = piece
    piece.ondataavailable = event => { if (event.data.size) chunks.push(event.data) }
    piece.onerror = () => fail('Audio recording failed. Please try again.', 'mic')
    piece.onstop = () => pieceStopped(piece)
    try { piece.start() }
    catch { return fail('Could not start audio recording. Check microphone access and try again.', 'mic') }
    limitTimer = window.setTimeout(() => {
      if (piece.state !== 'recording') return
      if (pieces.length + 1 >= MAX_PIECES) cutOff = true
      else rotating = true
      piece.stop()
    }, PIECE_MS)
  }

  function pieceStopped(piece: MediaRecorder) {
    window.clearTimeout(limitTimer)
    if (cancelled || finished) { stopTracks(); return }
    const audio = new Blob(chunks, { type: piece.mimeType || 'audio/webm' })
    if (audio.size) pieces.push(transcribe(audio).then(result => result.text.trim()))
    if (rotating && !stopped) { rotating = false; startPiece(); return } // keep recording: next piece
    rotating = false
    stopTracks()
    if (Date.now() - startedAt < 1000) { finished = true; return onResult({ text: '', error: 'Please speak for at least one second.', reason: 'unclear' }) }
    if (!pieces.length) return fail('No audio was captured. Please try again.', 'unclear')
    void Promise.all(pieces).then(texts => {
      if (cancelled || finished) return
      finished = true
      const text = texts.filter(Boolean).join(' ')
      onResult(text ? (cutOff ? { text, cutOff } : { text }) : { text: '', error: 'I didn’t hear anything. Please try again.', reason: 'unclear' })
    }).catch(reason => {
      if (cancelled || finished) return
      finished = true
      onResult({ text: '', error: reason instanceof Error ? reason.message : 'Speech transcription failed. Please try again.', reason: 'server' })
    })
  }

  return {
    supported: true,
    start() {
      cancelled = false
      stopped = false
      finished = false
      cutOff = false
      rotating = false
      pieces = []
      window.clearTimeout(limitTimer)
      chunks = []
      void navigator.mediaDevices.getUserMedia({ audio: { noiseSuppression: true, echoCancellation: true, autoGainControl: true } }).then(media => {
        if (cancelled) { media.getTracks().forEach(track => track.stop()); return }
        if (stopped) {
          media.getTracks().forEach(track => track.stop())
          finished = true
          onResult({ text: '', error: 'Recording stopped before the microphone was ready. Please try again.', reason: 'unclear' })
          return
        }
        stream = media
        if (onLevel) { audioMonitor = createAudioLevelMonitor(onLevel, media); audioMonitor.start() }
        startedAt = Date.now()
        startPiece()
      }).catch(reason => {
        if (cancelled) return
        const name = reason instanceof DOMException ? reason.name : ''
        if (name === 'NotAllowedError' || name === 'PermissionDeniedError' || name === 'SecurityError') {
          fail('Microphone permission was denied. Allow microphone access and try again.', 'mic')
        } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
          fail('No microphone was found. Connect a microphone or use Type instead.', 'mic')
        } else {
          fail('Could not access the microphone. Check browser permissions and try again.', 'mic')
        }
      })
    },
    stop() {
      if (stopped) return
      stopped = true
      if (recorder?.state === 'recording') {
        try { recorder.stop() }
        catch { fail('Could not stop the audio recording. Please try again.') }
      }
    },
    cancel() {
      cancelled = true
      window.clearTimeout(limitTimer)
      if (recorder?.state === 'recording') { try { recorder.stop() } catch { /* discard the failed recording */ } }
      stopTracks()
    },
  }
}

export function speechRecognitionSupported(): boolean {
  const speechWindow = window as SpeechWindow
  return Boolean(speechWindow.SpeechRecognition ?? speechWindow.webkitSpeechRecognition)
}

export function createSpeechRecognition(onResult: (result: SpeechResult) => void, onInterim?: (text: string) => void): SpeechRecognitionController {
  const SpeechRecognition = (window as SpeechWindow).SpeechRecognition ?? (window as SpeechWindow).webkitSpeechRecognition
  if (!SpeechRecognition) return { supported: false, start() {}, stop() {}, cancel() {} }
  const Constructor = SpeechRecognition

  let recognition: Recognition | null = null
  let startedAt = 0
  let transcript = ''
  let alternatives: string[] = []
  let finished = false
  let listening = false
  let language: 'ta-IN' | 'en-IN' = 'ta-IN'

  function finish(result: SpeechResult) {
    if (finished) return
    finished = true
    listening = false
    onResult(result)
  }

  function create() {
    const instance = new Constructor()
    recognition = instance
    instance.lang = language
    instance.interimResults = true
    instance.continuous = true
    instance.maxAlternatives = 3 // Chrome's other guesses; the backend keeps the one that fits the shop
    instance.onresult = event => {
      if (finished || recognition !== instance) return
      let interim = ''
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i]
        if (!result.isFinal) { interim += result[0].transcript; continue }
        const before = transcript
        transcript += result[0].transcript
        alternatives = Array.from({ length: Math.max(0, (result.length ?? 1) - 1) }, (_, j) => before + result[j + 1].transcript)
      }
      onInterim?.(interim.trim())
    }
    instance.onerror = event => {
      if (finished || recognition !== instance) return
      if (event.error === 'language-not-supported' && language === 'ta-IN') {
        language = 'en-IN'
        create()
        try { recognition?.start() } catch { finish({ text: '', error: 'Could not start speech recognition. Please try again.' }) }
        return
      }
      if (event.error === 'no-speech') return
      const message = event.error === 'not-allowed' || event.error === 'service-not-allowed'
        ? 'Microphone permission was denied. Allow microphone access and try again.'
        : 'Speech recognition had a problem. Please try again.'
      finish({ text: '', error: message, reason: event.error === 'not-allowed' || event.error === 'service-not-allowed' || event.error === 'audio-capture' ? 'mic' : undefined })
    }
    instance.onend = () => {
      if (finished || recognition !== instance) return
      if (listening) {
        create()
        try { recognition?.start() } catch { finish({ text: '', error: 'Speech recognition could not continue. Please try again.' }) }
        return
      }
      if (Date.now() - startedAt < 1000) return finish({ text: '', error: 'Please speak for at least one second.', reason: 'unclear' })
      if (!transcript.trim()) return finish({ text: '', error: 'I didn’t hear anything. Please try again.', reason: 'unclear' })
      const text = transcript.trim()
      const others = [...new Set(alternatives.map(guess => guess.trim()))].filter(guess => guess && guess !== text)
      finish(others.length ? { text, alternatives: others } : { text })
    }
  }
  return {
    supported: true,
    start() {
      transcript = ''
      alternatives = []
      finished = false
      listening = true
      language = 'ta-IN'
      startedAt = Date.now()
      create()
      try { recognition?.start() } catch { finish({ text: '', error: 'Speech recognition could not start. Please try again.' }) }
    },
    stop() {
      if (!recognition || finished) return
      listening = false
      try { recognition.stop() } catch { finish({ text: '', error: 'Speech recognition could not stop. Please try again.' }) }
    },
    cancel() {
      listening = false
      finished = true
      try { recognition?.abort() } catch { /* Recognition may already have ended. */ }
    },
  }
}