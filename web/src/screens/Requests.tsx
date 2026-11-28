import { useCallback, useEffect, useState } from 'react'
import { getRequests, markCalled, parseApiDate, undoRequest, type RequestItem } from '../api'

export default function Requests() {
  const [items, setItems] = useState<RequestItem[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [now, setNow] = useState(Date.now())
  const refresh = useCallback(async () => { setBusy(true); setError(''); try { setItems(await getRequests()) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load requests.') } finally { setBusy(false) } }, [])
  useEffect(() => { void refresh() }, [refresh])
  useEffect(() => {
    if (!items.some(item => item.status === 'waiting')) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [items])
  async function update(id: number, action: 'called' | 'undo') { setBusy(true); setError(''); try { if (action === 'called') await markCalled(id); else await undoRequest(id); await refresh() } catch (e) { setError(e instanceof Error ? e.message : 'Could not update this request.') } finally { setBusy(false) } }
  return <section className="data-screen"><div className="screen-heading"><div><span className="eyebrow">CUSTOMER FOLLOW-UP</span><h2>Requests</h2></div><button className="refresh" onClick={() => void refresh()} disabled={busy}>Refresh</button></div>
    {busy && !items.length && <p className="status-card">Loading requests…</p>}{error && <p className="error-card" role="alert">{error}</p>}{!busy && !error && !items.length && <p className="empty-card">No customer requests yet.</p>}
    {items.map(item => {
      const createdAt = parseApiDate(item.created_at).getTime()
      const undoSeconds = Math.max(0, Math.ceil((10000 - (now - createdAt)) / 1000))
      return <article className="data-card" key={item.id}><div className="card-top"><strong>{item.customer || 'Customer'}</strong><span className={`status-chip ${item.status}`}>{item.status}</span></div><p>{item.item}{item.size ? ` · ${item.size}` : ''}</p><span>{item.count} requested · {item.value_inr == null ? 'Value unknown' : `₹${item.value_inr}`}</span><small>Added {parseApiDate(item.created_at).toLocaleString()}</small>{item.arrived_at && <small>Arrived {parseApiDate(item.arrived_at).toLocaleString()}</small>}{item.called_at && <small>Called {parseApiDate(item.called_at).toLocaleString()}</small>}<div className="row-actions">{item.status === 'arrived' && item.customer_phone && <a className="row-action-link" href={`tel:+${item.customer_phone}`}>Call customer</a>}{item.status !== 'called' && <button disabled={busy} onClick={() => void update(item.id, 'called')}>Mark called</button>}{item.status === 'waiting' && undoSeconds > 0 && <button className="secondary" disabled={busy} onClick={() => void update(item.id, 'undo')}>Undo ({undoSeconds}s)</button>}</div></article>
    })}
  </section>
}
