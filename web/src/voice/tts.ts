export function stopSpeaking() { if ('speechSynthesis' in window) window.speechSynthesis.cancel() }

export function speak(tamil: string, english: string): Promise<void> {
  if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) return Promise.reject(new Error('Spoken replies are not available in this browser.'))
  window.speechSynthesis.cancel()
  const voices = window.speechSynthesis.getVoices()
  const tamilVoice = voices.find(item => item.lang.toLowerCase().startsWith('ta'))
  const preferTamil = !!tamil.trim() || /[\u0b80-\u0bff]/.test(english)
  const voice = (preferTamil ? tamilVoice : undefined) ?? voices.find(item => item.lang.toLowerCase().startsWith('en-in')) ?? voices.find(item => item.lang.toLowerCase().startsWith('en'))
  const text = voice?.lang.toLowerCase().startsWith('ta') ? tamil.trim() || english : english.trim() || tamil
  const utterance = new SpeechSynthesisUtterance(text)
  if (voice) utterance.voice = voice
  utterance.lang = voice?.lang ?? (/[\u0b80-\u0bff]/.test(text) ? 'ta-IN' : 'en-IN')
  return new Promise((resolve, reject) => {
    utterance.onend = () => resolve()
    utterance.onerror = event => {
      if (event.error === 'canceled' || event.error === 'interrupted') resolve()
      else reject(new Error('Could not play the spoken reply.'))
    }
    window.speechSynthesis.speak(utterance)
  })
}
