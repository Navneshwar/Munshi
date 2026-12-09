import { useState } from 'react'
import { getOrderDraft, type OrderDraft, type RecordId, type SupplierOrder } from '../api'

// Supplier-wise reorder cards on Home: review the draft, then open WhatsApp. Nothing is sent automatically.
export default function SupplierOrders({ orders }: { orders: SupplierOrder[] }) {
  const [error, setError] = useState('')
  const [draft, setDraft] = useState<OrderDraft | null>(null)
  const [busy, setBusy] = useState(false)
  const [showMore, setShowMore] = useState(false)
  async function prepareOrder(id: RecordId) {
    setError('')
    setDraft(null)
    setBusy(true)
    try {
      const next = await getOrderDraft(id)
      if (!next.text || !next.wa_link) { setError(`There is nothing to order from ${next.supplier} right now.`); return }
      setDraft(next)
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not prepare the order.') }
    finally { setBusy(false) }
  }
  return <section className="data-section">
    <h3>Supplier orders</h3>
    {!orders.length && <p className="empty-note">Nothing to order right now.</p>}
    {orders.slice(0, showMore ? orders.length : 3).map(order => <div className="data-row" key={order.supplier_id}><strong>{order.supplier}</strong><span>{order.lines.map(line => `${line.label}: ${line.qty} ${line.unit}`).join(' · ')}</span><button className="small-action" disabled={busy} onClick={() => void prepareOrder(order.supplier_id)}>{busy ? 'Preparing draft…' : 'Send on WhatsApp'}</button></div>)}
    {orders.length > 3 && <button className="view-more" onClick={() => setShowMore(value => !value)}>{showMore ? 'View less' : `View more (${orders.length - 3})`}</button>}
    {error && <div className="error-card" role="alert">{error}</div>}
    {draft && <article className="data-card order-draft"><div className="card-top"><strong>Order for {draft.supplier}</strong><button className="inline-action" onClick={() => setDraft(null)}>Close</button></div><pre>{draft.text}</pre><p>WhatsApp will open with this draft. It will not be sent automatically.</p><a className="primary-action" href={draft.wa_link!} target="_blank" rel="noreferrer">Open WhatsApp</a></article>}
  </section>
}
