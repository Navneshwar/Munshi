import { useEffect, useState, type FormEvent } from 'react'
import { getItems, receiveStock, type ReceiveResult, type StockItem } from '../api'

export default function Stock() {
  const [items, setItems] = useState<StockItem[]>([])
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [receipt, setReceipt] = useState<ReceiveResult | null>(null)
  const [itemId, setItemId] = useState('')
  const [quantity, setQuantity] = useState('')
  const [location, setLocation] = useState<'showcase' | 'godown'>('godown')

  async function refresh(search = query) {
    setBusy(true)
    setError('')
    try { setItems(await getItems(search)) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load stock.') }
    finally { setBusy(false) }
  }

  async function receive(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const qty = Number(quantity)
    if (!itemId || !Number.isInteger(qty) || qty <= 0) {
      setError('Choose an item and enter a whole quantity greater than zero.')
      return
    }

    setBusy(true)
    setError('')
    setReceipt(null)
    try {
      const result = await receiveStock(Number(itemId), qty, location)
      setReceipt(result)
      setQuantity('')
      try { setItems(await getItems(query)) }
      catch { setError('Stock was received, but the updated inventory could not be loaded. Use Refresh to try again.') }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not receive this stock.')
    } finally { setBusy(false) }
  }

  useEffect(() => { void refresh('') }, [])
  return <section className="data-screen"><div className="screen-heading"><div><span className="eyebrow">SHOP INVENTORY</span><h2>Stock</h2></div><button className="refresh" onClick={() => void refresh()} disabled={busy}>Refresh</button></div><form className="stock-search" onSubmit={e => { e.preventDefault(); void refresh() }}><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search items" aria-label="Search stock"/><button disabled={busy}>Search</button></form>
    <section className="data-section receive-section"><h3>Receive stock</h3><p>Add arriving stock to an item and location. Munshi will show any customer callbacks triggered by the backend.</p>
      <form className="receive-form" onSubmit={event => void receive(event)}>
        <label>Item<select required value={itemId} onChange={event => setItemId(event.target.value)}><option value="">Choose an item</option>{items.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>
        <label>Quantity<input required type="number" min="1" step="1" inputMode="numeric" value={quantity} onChange={event => setQuantity(event.target.value)} /></label>
        <label>Location<select value={location} onChange={event => setLocation(event.target.value as 'showcase' | 'godown')}><option value="godown">Godown</option><option value="showcase">Showcase</option></select></label>
        <button className="primary-action" disabled={busy || !items.length}>{busy ? 'Saving…' : 'Receive stock'}</button>
      </form>
    </section>
    {receipt && <article className="success-card" role="status"><strong>Stock received</strong><p>Showcase: {receipt.balances.showcase} · Godown: {receipt.balances.godown} · Total: {receipt.balances.total}</p>{receipt.callbacks.length > 0 && <><h3>Customers to call</h3>{receipt.callbacks.map(callback => <p key={callback.id}>{callback.customer || 'Customer'} · {callback.item}: {callback.reply_en}</p>)}</>}</article>}
    {busy && !items.length && <p className="status-card">Loading stock…</p>}{error && <p className="error-card" role="alert">{error}</p>}{!busy && !error && !items.length && <p className="empty-card">No inventory items found.</p>}
    {items.map(item => <article className={`data-card ${item.low ? 'low-stock' : ''}`} key={item.id}><div className="card-top"><strong>{item.label}</strong>{item.low && <span className="status-chip waiting">Low stock</span>}</div><p>Showcase <b>{item.showcase}</b> · Godown <b>{item.godown}</b></p><span>Total {item.total} {item.unit} · Reorder level {item.reorder_level}</span><small>{item.supplier ? `Supplier: ${item.supplier}` : 'No supplier listed'}</small></article>)}
  </section>
}
