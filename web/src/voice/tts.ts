export function stopSpeaking() { if ('speechSynthesis' in window) window.speechSynthesis.cancel() }

export function speak(tamil: string, english: string): Promise<void> {
  if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) return Promise.reject(new Error('Spoken replies are not available in this browser.'))
  window.speechSynthesis.cancel()
  const voices = window.speechSynthesis.getVoices()
  const voice = voices.find(item => item.lang.toLowerCase().startsWith('ta')) ?? voices.find(item => item.lang.toLowerCase().startsWith('en-in'))
  const utterance = new SpeechSynthesisUtterance(voice?.lang.toLowerCase().startsWith('ta') ? tamil : english)
  if (voice) utterance.voice = voice
  utterance.lang = voice?.lang ?? 'en-IN'
  return new Promise((resolve, reject) => {
    utterance.onend = () => resolve()
    utterance.onerror = event => {
      if (event.error === 'canceled' || event.error === 'interrupted') resolve()
      else reject(new Error('Could not play the spoken reply.'))
    }
    window.speechSynthesis.speak(utterance)
  })
}
