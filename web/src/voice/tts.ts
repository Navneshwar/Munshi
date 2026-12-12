import { fetchSpeech } from '../api'

// Sarvam speaks natural Tamil on any device; set from /api/health (voice_tts_ready).
let serverVoice = false
export function useServerVoice(ready: boolean) { serverVoice = ready }
let playing: HTMLAudioElement | null = null

// Bumped by every speak/stop, so a reply that was still waiting for voices is dropped once it is stale.
let generation = 0

export function stopSpeaking() {
  generation += 1
  playing?.pause()
  playing = null
  if ('speechSynthesis' in window) window.speechSynthesis.cancel()
}

// Chrome loads its voices in the background: on the first call getVoices() is empty, which would
// skip the Tamil voice. Wait for 'voiceschanged' once, at most one second.
function loadVoices(): Promise<SpeechSynthesisVoice[]> {
  const synth = window.speechSynthesis
  const ready = synth.getVoices()
  if (ready.length || typeof synth.addEventListener !== 'function') return Promise.resolve(ready)
  return new Promise(resolve => {
    const done = () => { window.clearTimeout(timer); synth.removeEventListener('voiceschanged', done); resolve(synth.getVoices()) }
    const timer = window.setTimeout(done, 1000)
    synth.addEventListener('voiceschanged', done)
  })
}

async function speakOnServer(text: string, mine: number) {
  const blob = await fetchSpeech(text, /[஀-௿]/.test(text) ? 'ta-IN' : 'en-IN')
  if (mine !== generation) return
  const url = URL.createObjectURL(blob)
  const audio = new Audio(url)
  playing = audio
  try {
    await new Promise<void>((resolve, reject) => {
      audio.onended = () => resolve()
      audio.onpause = () => resolve() // stopSpeaking() pauses it
      audio.onerror = () => reject(new Error('Could not play the spoken reply.'))
      audio.play().catch(reject)
    })
  } finally { URL.revokeObjectURL(url); if (playing === audio) playing = null }
}

export async function speak(tamil: string, english: string): Promise<void> {
  stopSpeaking()
  const mine = generation
  if (serverVoice) {
    try { return await speakOnServer(tamil.trim() || english.trim(), mine) }
    catch { if (mine !== generation) return } // fall back to the browser voice
  }
  if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) throw new Error('Spoken replies are not available in this browser.')
  const voices = await loadVoices()
  if (mine !== generation) return
  const tamilVoice = voices.find(item => item.lang.toLowerCase().startsWith('ta'))
  const preferTamil = !!tamil.trim() || /[஀-௿]/.test(english)
  const voice = (preferTamil ? tamilVoice : undefined) ?? voices.find(item => item.lang.toLowerCase().startsWith('en-in')) ?? voices.find(item => item.lang.toLowerCase().startsWith('en'))
  const text = voice?.lang.toLowerCase().startsWith('ta') ? tamil.trim() || english : english.trim() || tamil
  const utterance = new SpeechSynthesisUtterance(text)
  if (voice) utterance.voice = voice
  utterance.lang = voice?.lang ?? (/[஀-௿]/.test(text) ? 'ta-IN' : 'en-IN')
  return new Promise((resolve, reject) => {
    utterance.onend = () => resolve()
    utterance.onerror = event => {
      if (event.error === 'canceled' || event.error === 'interrupted') resolve()
      else reject(new Error('Could not play the spoken reply.'))
    }
    window.speechSynthesis.speak(utterance)
  })
}
