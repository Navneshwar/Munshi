export type SpeechResult = { text: string; error?: string }
type RecognitionResult = { [index: number]: { transcript: string }; isFinal: boolean }
type RecognitionEvent = { resultIndex: number; results: ArrayLike<RecognitionResult> }
type RecognitionError = { error: string }
type Recognition = {
  lang: string
  interimResults: boolean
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

export function createSpeechRecognition(onResult: (result: SpeechResult) => void): { start(): void; stop(): void; supported: boolean } {
  const SpeechRecognition = (window as SpeechWindow).SpeechRecognition ?? (window as SpeechWindow).webkitSpeechRecognition
  if (!SpeechRecognition) return { supported: false, start() {}, stop() {} }
  const Constructor = SpeechRecognition

  let recognition: Recognition
  let startedAt = 0
  let transcript = ''
  function create(language: 'ta-IN' | 'en-IN') {
    recognition = new Constructor()
    recognition.lang = language
    recognition.interimResults = false
    recognition.continuous = false
    recognition.onresult = event => {
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        if (event.results[i].isFinal) transcript += event.results[i][0].transcript
      }
    }
    recognition.onerror = event => {
      if (event.error === 'language-not-supported' && language === 'ta-IN') {
        create('en-IN')
        try { recognition.start() } catch { onResult({ text: '', error: 'Could not start speech recognition. Please try again.' }) }
        return
      }
      onResult({ text: '', error: event.error === 'not-allowed' || event.error === 'service-not-allowed' ? 'Microphone permission was denied. Allow microphone access and try again.' : 'Speech recognition had a problem. Please try again.' })
    }
    recognition.onend = () => {
      if (Date.now() - startedAt < 1000) return onResult({ text: '', error: 'Please speak for at least one second.' })
      if (!transcript.trim()) return onResult({ text: '', error: 'I didn’t hear anything. Please try again.' })
      onResult({ text: transcript.trim() })
    }
  }
  return {
    supported: true,
    start() { transcript = ''; startedAt = Date.now(); create('ta-IN'); try { recognition.start() } catch { onResult({ text: '', error: 'Speech recognition is already active. Please try again.' }) } },
    stop() { recognition.stop() },
  }
}
