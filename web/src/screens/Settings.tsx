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
    try { setShop(await updateSettings(shop)); setMessage('Shop settings saved.') }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not save shop settings.') }
    finally { setSavingSettings(false) }
  }

  const ttsAvailable = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window

  return <section className="data-screen settings-screen">
    <div className="screen-heading"><div><span className="eyebrow">PREFERENCES & STATUS</span><h2>Settings</h2></div><button className="refresh" onClick={onBack}>Back to shop</button></div>

    <section className="data-section"><h3>Shop details</h3>{shop ? <form className="receive-form contact-form" onSubmit={event => void saveShop(event)}><label>Shop name<input value={shop.shop_name} onChange={event => setShop({ ...shop, shop_name: event.target.value })} /></label><label>Phone<input value={shop.phone ?? ''} onChange={event => setShop({ ...shop, phone: event.target.value || null })} /></label><label>Address<input value={shop.address ?? ''} onChange={event => setShop({ ...shop, address: event.target.value || null })} /></label><label>Language<input value={shop.language} onChange={event => setShop({ ...shop, language: event.target.value })} /></label><label>Quantity unit<input value={shop.units.quantity ?? ''} onChange={event => setShop({ ...shop, units: { ...shop.units, quantity: event.target.value } })} /></label><button className="primary-action" disabled={savingSettings}>{savingSettings ? 'Saving…' : 'Save shop details'}</button></form> : loading && <p className="status-card">Loading shop details…</p>}</section>

    <section className="data-section"><h3>Voice on this device</h3>
      <div className="data-row"><strong>Speech input</strong><span>{speechRecognitionSupported() ? 'Browser speech recognition is available. Tamil is tried first, with English as a fallback.' : 'Browser speech recognition is unavailable. Use Type instead.'}</span></div>
      <div className="data-row"><strong>Spoken replies</strong><span>{ttsAvailable ? 'Browser speech is available. A Tamil voice is used when the device provides one; otherwise Munshi uses an English voice.' : 'Browser speech is unavailable. Munshi will show written replies instead.'}</span></div>
    </section>

    <section className="data-section"><h3>Optional services</h3>
      {loading && <p className="status-card">Checking service status…</p>}
      {error && <p className="error-card" role="alert">{error} <button className="small-action" onClick={() => void refresh()}>Try again</button></p>}
      {health && <>
        <div className="data-row"><strong>OpenAI features</strong><span>{health.keys.openai ? 'API key is configured. Optional backend speech and language features may use it.' : 'API key is not set. The key-free parser and browser speech input remain available.'}</span></div>
        <div className="data-row"><strong>Groq (free language model)</strong><span>{health.keys.groq ? 'Groq key is set. Sentences the rules miss are sent to Groq first.' : 'Not set. Sentences the rules miss use OpenAI if its key is set.'}</span></div>
        <div className="data-row"><strong>Local AI model</strong><span>{health.keys.local_ai ? 'Local model is ready. Used for sentences the rules miss when no Groq or OpenAI key is set.' : 'Not running. Start with: docker compose --profile local-ai up'}</span></div>
        <div className="data-row"><strong>Google TTS key</strong><span>{health.keys.google_tts ? 'Key is configured. Spoken replies in this screen use voices available in your browser.' : 'Not configured. Browser speech remains available where supported.'}</span></div>
      </>}
    </section>

    <section className="data-section"><h3>Demo shop</h3><p className="settings-description">Load the fictional sample catalogue and stock when the database is empty. Existing shop data is kept when the sample shop is already loaded.</p>
      <button className="primary-action" disabled={savingSample} onClick={() => void loadSample()}>{savingSample ? 'Loading sample shop…' : 'Load sample shop'}</button>
      {message && <p className="success-card" role="status">{message}</p>}
    </section>
  </section>
}
