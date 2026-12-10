import { useEffect, useState, type FormEvent } from 'react'
import { getHealth, getSettings, loadSampleData, updateSettings, type Health, type ShopSettings } from '../api'
import { speechRecognitionSupported } from '../voice/stt'

export default function Settings({ onBack }: { onBack: () => void }) {
  const [health, setHealth] = useState<Health | null>(null)
  const [loading, setLoading] = useState(true)
  const [savingSample, setSavingSample] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [shop, setShop] = useState<ShopSettings | null>(null)
  const [savingSettings, setSavingSettings] = useState(false)

  async function refresh() {
    setLoading(true)
    setError('')
    try { const [service, settings] = await Promise.all([getHealth(), getSettings()]); setHealth(service); setShop(settings) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not check service status.') }
    finally { setLoading(false) }
  }

  useEffect(() => { void refresh() }, [])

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

  async function saveShop(event: FormEvent) {
    event.preventDefault()
    if (!shop) return
    setSavingSettings(true); setError(''); setMessage('')
    try { setShop(await updateSettings({ shop_name: shop.shop_name })); setMessage('Shop name saved.') }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not save shop settings.') }
    finally { setSavingSettings(false) }
  }

  const ttsAvailable = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window

  return <section className="data-screen settings-screen">
    <div className="screen-heading"><div><span className="eyebrow">PREFERENCES & STATUS</span><h2>Settings</h2></div><button className="refresh" onClick={onBack}>Back to shop</button></div>

    <section className="data-section"><h3>Shop details</h3>{shop ? <form className="receive-form contact-form" onSubmit={event => void saveShop(event)}><label>Shop name<input value={shop.shop_name} onChange={event => setShop({ ...shop, shop_name: event.target.value })} /></label><p className="settings-description">The current database stores the shop name only. Contact details, language and unit preferences are not available to save yet.</p><button className="primary-action" disabled={savingSettings}>{savingSettings ? 'Saving…' : 'Save shop name'}</button></form> : loading && <p className="status-card">Loading shop details…</p>}</section>

    <section className="data-section"><h3>Voice on this device</h3>
      <div className="data-row"><strong>Speech input</strong><span>{speechRecognitionSupported() ? 'Browser speech recognition is available. Tamil is tried first, with English as a fallback.' : 'Browser speech recognition is unavailable. Use Type instead.'}</span></div>
      <div className="data-row"><strong>Spoken replies</strong><span>{ttsAvailable ? 'Browser speech is available. A Tamil voice is used when the device provides one; otherwise Munshi uses an English voice.' : 'Browser speech is unavailable. Munshi will show written replies instead.'}</span></div>
    </section>

    <section className="data-section"><h3>Optional services</h3>
      {loading && <p className="status-card">Checking service status…</p>}
      {error && <p className="error-card" role="alert">{error} <button className="small-action" onClick={() => void refresh()}>Try again</button></p>}
      {health && <>
        <div className="data-row"><strong>Groq language model</strong><span>{health.keys.groq ? 'Configured and preferred for language parsing.' : 'Not configured.'}</span></div>
        <div className="data-row"><strong>Gemini language model</strong><span>{health.keys.gemini ? 'Configured as a parsing fallback.' : 'Not configured.'}</span></div>
        <div className="data-row"><strong>Server speech recognition</strong><span>{health.keys.voice_stt_ready ? `${health.keys.voice_stt_provider} is configured and is used first. Browser speech is the fallback.` : 'No server transcription key is configured. Munshi uses browser speech recognition, then typed input if needed.'}</span></div>
        <div className="data-row"><strong>Sarvam</strong><span>{health.keys.sarvam ? 'Key is configured. Select VOICE_STT_PROVIDER=sarvam for demo or final testing.' : 'Not configured.'}</span></div>
        <div className="data-row"><strong>Krisp</strong><span>{health.keys.krisp ? 'Key is configured; audio isolation is not enabled in this recording flow.' : 'Not configured.'}</span></div>
        <div className="data-row"><strong>Local AI model</strong><span>{health.keys.local_ai ? 'Local model is ready for language parsing.' : 'Not running. Start with: docker compose --profile local-ai up'}</span></div>
      </>}
    </section>

    <section className="data-section"><h3>Demo shop</h3><p className="settings-description">Load the fictional sample catalogue and stock when the database is empty. Existing shop data is kept when the sample shop is already loaded.</p>
      <button className="primary-action" disabled={savingSample} onClick={() => void loadSample()}>{savingSample ? 'Loading sample shop…' : 'Load sample shop'}</button>
      {message && <p className="success-card" role="status">{message}</p>}
    </section>
  </section>
}
