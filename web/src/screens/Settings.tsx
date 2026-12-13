import { useEffect, useRef, useState, type FormEvent } from 'react'
import { getHealth, getMe, getSettings, getTeam, inviteStaff, loadSampleData, removeStaff, transcribeAudio, updateSettings, type Health, type Me, type ShopSettings, type TeamMember } from '../api'
import { authEnabled, signOut } from '../auth'
import DataButtons from '../components/DataButtons'
import { InfoTip } from '../components/ui'
import { applyTheme, getTheme, themes, type ThemeId } from '../theme'
import { getVoicePrefs, saveVoicePrefs, type VoicePrefs } from '../voice/prefs'
import { createAudioTranscription, createSpeechRecognition, type SpeechRecognitionController, type SpeechResult } from '../voice/stt'
import { speak, stopSpeaking, useServerVoice } from '../voice/tts'

const speeds: { label: string; rate: number }[] = [{ label: 'Slow', rate: 0.75 }, { label: 'Normal', rate: 1 }, { label: 'Fast', rate: 1.25 }]

function Status({ on, name, detail }: { on: boolean; name: string; detail: string }) {
  return <div className="data-row service-status"><strong><span className={on ? 'status-dot on' : 'status-dot'} aria-hidden="true" />{name}</strong><span>{detail}</span></div>
}

export default function Settings({ onBack }: { onBack: () => void }) {
  const [health, setHealth] = useState<Health | null>(null)
  const [loading, setLoading] = useState(true)
  const [savingSample, setSavingSample] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [shop, setShop] = useState<ShopSettings | null>(null)
  const [savingSettings, setSavingSettings] = useState(false)
  const [me, setMe] = useState<Me | null>(null)
  const [team, setTeam] = useState<TeamMember[]>([])
  const [inviteEmail, setInviteEmail] = useState('')
  const [voice, setVoice] = useState<VoicePrefs>(getVoicePrefs)
  const [theme, setTheme] = useState<ThemeId>(getTheme)
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([])
  const [testing, setTesting] = useState(false)
  const [heard, setHeard] = useState('')
  const [level, setLevel] = useState(0)
  const mic = useRef<SpeechRecognitionController | null>(null)
  const isOwner = me?.role !== 'staff'

  async function refresh() {
    setLoading(true)
    setError('')
    try {
      const [service, settings] = await Promise.all([getHealth(), getSettings()])
      setHealth(service); setShop(settings); useServerVoice(service.keys.voice_tts_ready === true)
    }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not check service status.') }
    finally { setLoading(false) }
  }

  async function refreshTeam() {
    if (!authEnabled()) return
    try { const account = await getMe(); setMe(account); setTeam(account.role === 'owner' ? await getTeam() : []) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load your account.') }
  }

  async function invite(event: FormEvent) {
    event.preventDefault()
    setError(''); setMessage('')
    try { await inviteStaff(inviteEmail.trim()); setInviteEmail(''); setMessage('Invitation saved. They can now sign in with that email.'); await refreshTeam() }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not invite that person.') }
  }

  async function remove(id: string) {
    setError(''); setMessage('')
    try { await removeStaff(id); await refreshTeam() }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not remove that person.') }
  }

  useEffect(() => {
    void refresh(); void refreshTeam()
    const synth = 'speechSynthesis' in window ? window.speechSynthesis : null
    const list = () => setVoices((synth?.getVoices() ?? []).filter(item => /^(ta|en)/i.test(item.lang)))
    list()
    synth?.addEventListener?.('voiceschanged', list)
    return () => { synth?.removeEventListener?.('voiceschanged', list); mic.current?.cancel(); stopSpeaking() }
  }, [])

  async function loadSample() {
    setSavingSample(true)
    setError('')
    setMessage('')
    try {
      const result = await loadSampleData()
      if (result.status === 'failed') setError('Could not load the sample shop.')
      else setMessage(result.loaded ? `Sample shop loaded with ${result.counts?.items ?? 'the available'} items.` : 'Sample shop is already loaded.')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not load the sample shop.')
    } finally { setSavingSample(false) }
  }

  async function save(event: FormEvent, fields: Partial<ShopSettings>, done: string) {
    event.preventDefault()
    setSavingSettings(true); setError(''); setMessage('')
    try { setShop(await updateSettings(fields)); setMessage(done) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not save shop settings.') }
    finally { setSavingSettings(false) }
  }

  function changeVoice(change: Partial<VoicePrefs>) {
    const next = { ...voice, ...change }
    setVoice(next); saveVoicePrefs(next)
  }

  function testMic() {
    if (testing) { mic.current?.stop(); return }
    setHeard('')
    const done = (result: SpeechResult) => {
      setTesting(false); setLevel(0)
      setHeard(result.error ? result.error : result.text.trim() ? `Munshi heard: “${result.text.trim()}”` : 'Nothing was heard. Speak a little louder or closer to the phone.')
    }
    let speech = health?.keys.voice_stt_ready ? createAudioTranscription(done, transcribeAudio, setLevel) : createSpeechRecognition(done)
    if (!speech.supported) speech = createSpeechRecognition(done)
    if (!speech.supported) { setHeard('This browser cannot record speech. Use typed input in Talk.'); return }
    mic.current = speech
    setTesting(true)
    speech.start()
  }

  const ttsAvailable = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window
  const keys = health?.keys
  const understanding = keys?.groq ? 'Groq understands sentences; the built-in rules take over if it fails.' : keys?.gemini ? 'Gemini understands sentences; the built-in rules take over if it fails.' : keys?.local_ai ? 'The local model understands sentences; the built-in rules take over if it fails.' : 'Built-in rules only. Add a free Groq or Gemini key for harder sentences.'
  const field = (name: keyof ShopSettings, label: string, props: Record<string, string> = {}) => shop && <label>{label}<input {...props} disabled={!isOwner} value={String(shop[name] ?? '')} onChange={event => setShop({ ...shop, [name]: event.target.value })} /></label>

  return <section className="data-screen settings-screen">
    <div className="screen-heading"><div><span className="eyebrow">PREFERENCES & STATUS</span><h2>Settings</h2></div><button className="refresh" onClick={onBack}>Back to shop</button></div>
    {error && <p className="error-card" role="alert">{error} <button className="small-action" onClick={() => void refresh()}>Try again</button></p>}
    {message && <p className="success-card" role="status">{message}</p>}

    <section className="data-section"><h3>Shop profile</h3>
      {shop ? <form className="receive-form contact-form" onSubmit={event => void save(event, { shop_name: shop.shop_name, phone: shop.phone, address: shop.address, gstin: shop.gstin, owner_whatsapp: shop.owner_whatsapp }, 'Shop profile saved.')}>
        {field('shop_name', 'Shop name', { required: 'required' })}
        {field('phone', 'Shop phone', { inputMode: 'tel', placeholder: '98400 12345' })}
        {field('address', 'Address')}
        {field('gstin', 'GSTIN (optional)', { placeholder: '33ABCDE1234F1Z5', maxLength: '15' })}
        {field('owner_whatsapp', 'Your WhatsApp number', { inputMode: 'tel', placeholder: '919840012345' })}
        <p className="settings-description">Shown on bills. Your WhatsApp number is used to send the morning briefing to yourself. You can also say it: “shop name-a Murugan Hardware-nu maathu”.</p>
        {isOwner && <button className="primary-action" disabled={savingSettings}>{savingSettings ? 'Saving…' : 'Save shop profile'}</button>}
      </form> : loading && <p className="status-card">Loading shop details…</p>}
    </section>

    {shop && <section className="data-section"><h3>Shop rules</h3>
      <form className="receive-form contact-form" onSubmit={event => void save(event, { default_reorder_level: Number(shop.default_reorder_level), confirm_quantity_above: Number(shop.confirm_quantity_above) }, 'Shop rules saved.')}>
        {field('default_reorder_level', 'Reorder when stock falls to', { type: 'number', min: '0', step: '1', required: 'required' })}
        <p className="settings-description">Used for items that have no reorder level of their own. <InfoTip text="Example: with 5, an item with no level of its own shows in Low stock and the supplier order when showcase + godown is 5 or less." /></p>
        {field('confirm_quantity_above', 'Ask again when a quantity is above', { type: 'number', min: '1', step: '1', required: 'required' })}
        <p className="settings-description">Munshi double-checks big numbers before saving, e.g. “60-a? Sariya-nu paarunga.” <InfoTip text="Catches “anju” heard as “aimbadhu” (5 vs 50). Applies to goods received, stock moves, bills and purchases made by voice." /></p>
        {isOwner && <button className="primary-action" disabled={savingSettings}>{savingSettings ? 'Saving…' : 'Save shop rules'}</button>}
      </form>
    </section>}

    {me?.auth && <section className="data-section"><h3>Account</h3>
      <div className="data-row"><strong>{me.email}</strong><span>{me.role === 'owner' ? 'Owner' : 'Staff: records and bills only'}</span></div>
      {me.role === 'owner' && <>
        {team.filter(member => member.status !== 'disabled').map(member => <div className="data-row" key={member.id}><strong>{member.email}</strong><span>{member.role === 'owner' ? 'Owner' : member.status === 'invited' ? 'Staff (invited)' : 'Staff'}</span>{member.role !== 'owner' && <button className="small-action" onClick={() => void remove(member.id)}>Remove</button>}</div>)}
        <form className="receive-form contact-form" onSubmit={event => void invite(event)}><label>Invite staff by email<input type="email" required value={inviteEmail} onChange={event => setInviteEmail(event.target.value)} /></label><button className="primary-action">Invite</button></form>
      </>}
      <button className="small-action" onClick={() => void signOut()}>Sign out</button>
    </section>}

    <section className="data-section"><h3>Voice on this phone <InfoTip text="Saved on this phone only, so each counter phone can have its own voice and speed." /></h3>
      <label className="check-row"><input type="checkbox" checked={voice.speak} onChange={event => changeVoice({ speak: event.target.checked })} />Speak replies out loud</label>
      <div className="section-tabs" role="group" aria-label="Spoken reply language">
        <button type="button" aria-pressed={voice.language === 'tamil'} onClick={() => changeVoice({ language: 'tamil' })}>Tamil / Tanglish</button>
        <button type="button" aria-pressed={voice.language === 'english'} onClick={() => changeVoice({ language: 'english' })}>English</button>
      </div>
      <div className="section-tabs" role="group" aria-label="Reply speed">
        {speeds.map(speed => <button type="button" key={speed.label} aria-pressed={voice.rate === speed.rate} onClick={() => changeVoice({ rate: speed.rate })}>{speed.label}</button>)}
      </div>
      {voices.length > 0 && <label className="voice-select">Voice<select value={voice.voice} onChange={event => changeVoice({ voice: event.target.value })}>
        <option value="">Automatic{keys?.voice_tts_ready ? ' (Sarvam Tamil voice)' : ''}</option>
        {voices.map(item => <option key={item.voiceURI} value={item.voiceURI}>{item.name} ({item.lang})</option>)}
      </select></label>}
      <div className="row-actions">
        <button type="button" className="small-action" disabled={!voice.speak || !ttsAvailable && !keys?.voice_tts_ready} onClick={() => void speak('Vanakkam! Naan Munshi. Enna venum?', 'Hello! I am Munshi. What do you need?').catch(reason => setHeard(reason instanceof Error ? reason.message : 'Could not play the voice.'))}>Play a sample</button>
        <button type="button" className={testing ? 'primary-action' : 'small-action'} onClick={testMic}>{testing ? 'Stop and show what I heard' : 'Test the microphone'}</button>
      </div>
      {testing && <div className="mic-meter" role="meter" aria-label="Microphone level" aria-valuemin={0} aria-valuemax={1} aria-valuenow={level}><span style={{ width: `${Math.round(level * 100)}%` }} /></div>}
      {testing && <p className="settings-description">Say a sentence the way you would at the counter, e.g. “anchor bolt anju box godown-la irundhu showcase-ku”.</p>}
      {heard && <p className="status-card" role="status">{heard}</p>}
    </section>

    <section className="data-section"><h3>Colour theme <InfoTip text="Changes the colour of buttons, tabs and highlights on this device. Text stays dark on light backgrounds for easy reading." /></h3>
      <div className="theme-options" role="group" aria-label="Colour theme">{themes.map(option => <button type="button" key={option.id} aria-pressed={theme === option.id}
        onClick={() => { applyTheme(option.id); setTheme(option.id) }}><span className="theme-swatch" aria-hidden="true"><span style={{ background: option.brand }} /><span style={{ background: option.tint }} /></span>{option.name}</button>)}</div>
    </section>

    <section className="data-section"><h3>Services <InfoTip text="Green means a faster or better online service is set up. Grey means Munshi is using the free built-in backup, which still works." /></h3>
      {loading && <p className="status-card">Checking service status…</p>}
      {keys && <>
        <Status on={!!keys.voice_stt_ready} name="Hearing" detail={keys.voice_stt_ready ? `${keys.voice_stt_provider ?? 'Server'} speech recognition, with the browser as backup.` : 'Browser speech recognition. Typing always works.'} />
        <Status on={!!(keys.groq || keys.gemini || keys.local_ai)} name="Understanding" detail={understanding} />
        <Status on={!!keys.voice_tts_ready} name="Speaking" detail={keys.voice_tts_ready ? 'Sarvam Tamil voice, with the phone’s own voice as backup.' : 'The phone’s own voice.'} />
      </>}
    </section>

    <section className="data-section"><h3>Your data</h3>
      <p className="settings-description">Download everything as one Excel file (a sheet each for items, customers, suppliers, stock, bills, purchases, payments and requests), or load your catalogue from a CSV or Excel file. Uploads show a preview first.</p>
      {isOwner ? <div className="row-actions"><DataButtons labelled exports={[{ module: 'all', label: 'all my data' }]} importModule="products" importLabel="Import catalogue" /></div> : <p className="status-card">Only the owner can download or import data.</p>}
    </section>

    <section className="data-section"><h3>Privacy</h3>
      <p className="settings-description">Your shop’s records are kept separate from every other shop. What you say to Munshi is sent to the speech and language services listed above so it can be understood. Customer phone numbers are only for calling back about items they asked for: save a number only when the customer agrees, and tick “Customer agreed” in People. Munshi never messages a customer on its own; you open every WhatsApp message yourself. Written with India’s Digital Personal Data Protection Act, 2023 in mind.</p>
    </section>

    <section className="data-section"><h3>Demo shop</h3><p className="settings-description">Fill your empty shop with a sample catalogue, stock, customers and bill history so you can try Munshi. It only works while your shop has no data of its own, and it never changes data you added.</p>
      <button className="primary-action" disabled={savingSample} onClick={() => void loadSample()}>{savingSample ? 'Loading sample shop…' : 'Load sample shop'}</button>
    </section>
  </section>
}
