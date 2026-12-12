// Bumped by every speak/stop, so a reply that was still waiting for voices is dropped once it is stale.
let generation = 0

export function stopSpeaking() {
  generation += 1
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

export async function speak(tamil: string, english: string): Promise<void> {
  if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) throw new Error('Spoken replies are not available in this browser.')
  stopSpeaking()
  const mine = generation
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
