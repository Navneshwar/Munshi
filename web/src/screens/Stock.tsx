import { useEffect, useState } from 'react'
import { getItems, type StockItem } from '../api'

export default function Stock() {
  const [items, setItems] = useState<StockItem[]>([])
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function refresh(search = query) { setBusy(true); setError(''); try { setItems(await getItems(search)) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load stock.') } finally { setBusy(false) } }
  useEffect(() => { void refresh('') }, [])
  return <section className="data-screen"><div className="screen-heading"><div><span className="eyebrow">SHOP INVENTORY</span><h2>Stock</h2></div><button className="refresh" onClick={() => void refresh()} disabled={busy}>Refresh</button></div><form className="stock-search" onSubmit={e => { e.preventDefault(); void refresh() }}><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search items" aria-label="Search stock"/><button disabled={busy}>Search</button></form>
    {busy && !items.length && <p className="status-card">Loading stock…</p>}{error && <p className="error-card" role="alert">{error}</p>}{!busy && !error && !items.length && <p className="empty-card">No inventory items found.</p>}
    {items.map(item => <article className={`data-card ${item.low ? 'low-stock' : ''}`} key={item.id}><div className="card-top"><strong>{item.label}</strong>{item.low && <span className="status-chip waiting">Low stock</span>}</div><p>Showcase <b>{item.showcase}</b> · Godown <b>{item.godown}</b></p><span>Total {item.total} {item.unit} · Reorder level {item.reorder_level}</span><small>{item.supplier ? `Supplier: ${item.supplier}` : 'No supplier listed'}</small></article>)}
  </section>
}
