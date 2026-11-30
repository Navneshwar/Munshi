export type SpeechResult = { text: string; alternatives?: string[]; error?: string }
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
      finish({ text: '', error: message })
    }
    instance.onend = () => {
      if (finished || recognition !== instance) return
      if (listening) {
        create()
        try { recognition?.start() } catch { finish({ text: '', error: 'Speech recognition could not continue. Please try again.' }) }
        return
      }
      if (Date.now() - startedAt < 1000) return finish({ text: '', error: 'Please speak for at least one second.' })
      if (!transcript.trim()) return finish({ text: '', error: 'I didn’t hear anything. Please try again.' })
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
