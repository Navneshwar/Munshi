// Voice choices for this phone only (each counter phone has its own speaker and voices), so they live in the browser.
export type VoicePrefs = {
  speak: boolean // spoken replies on/off; written replies always show
  rate: number // 0.75 slow, 1 normal, 1.25 fast
  language: 'tamil' | 'english' // which reply line is spoken
  voice: string // a browser voice's voiceURI, '' = pick automatically
}

export const defaultVoicePrefs: VoicePrefs = { speak: true, rate: 1, language: 'tamil', voice: '' }
const KEY = 'munshi.voice'

export function getVoicePrefs(): VoicePrefs {
  try { return { ...defaultVoicePrefs, ...JSON.parse(localStorage.getItem(KEY) ?? '{}') } }
  catch { return defaultVoicePrefs }
}

export function saveVoicePrefs(prefs: VoicePrefs) {
  try { localStorage.setItem(KEY, JSON.stringify(prefs)) } catch { /* private mode: the choice lasts for this visit only */ }
}
