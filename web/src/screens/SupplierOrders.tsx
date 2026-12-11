import { useState } from 'react'
import { getOrderDraft, type OrderDraft, type RecordId, type SupplierOrder } from '../api'
import { CardHeader, button, card, primary, textLink } from '../components/ui'

// Supplier-wise reorder cards on Home: review the draft, then open WhatsApp. Nothing is sent automatically.
export default function SupplierOrders({ orders }: { orders: SupplierOrder[] }) {
  const [error, setError] = useState('')
  const [draft, setDraft] = useState<OrderDraft | null>(null)
  const [busy, setBusy] = useState(false)
  const [showMore, setShowMore] = useState(false)
  const [whatsappOpened, setWhatsappOpened] = useState(false)
  const [whatsappSent, setWhatsappSent] = useState(false)
  async function prepareOrder(id: RecordId) {
    setError('')
    setDraft(null)
    setWhatsappOpened(false)
    setWhatsappSent(false)
    setBusy(true)
    try {
      const next = await getOrderDraft(id)
      if (!next.text || !next.wa_link) { setError(`There is nothing to order from ${next.supplier} right now.`); return }
      setDraft(next)
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not prepare the order.') }
    finally { setBusy(false) }
  }
  return <section className={card}>
    <CardHeader title="Supplier orders" icon="truck" />
    {!orders.length && <p className="m-0 p-5 text-sm text-muted">Nothing to order right now.</p>}
    <ul className="m-0 list-none divide-y divide-line p-0">{orders.slice(0, showMore ? orders.length : 3).map(order => <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-3" key={order.supplier_id}><div className="min-w-0 flex-1"><div className="text-sm font-semibold">{order.supplier}</div><div className="mt-0.5 text-sm text-muted">{order.lines.map(line => `${line.label}: ${line.qty} ${line.unit}`).join(' · ')}</div></div><button className={button} disabled={busy} onClick={() => void prepareOrder(order.supplier_id)}>{busy ? 'Preparing draft…' : 'Send on WhatsApp'}</button></li>)}</ul>
    {orders.length > 3 && <button className={`${textLink} mx-5 border-0 bg-transparent p-0`} onClick={() => setShowMore(value => !value)}>{showMore ? 'View less' : `View more (${orders.length - 3})`}</button>}
    {error && <p className="m-5 rounded-lg bg-[#fbf0df] p-2.5 text-sm font-medium text-[#724616]" role="alert">{error}</p>}
    {draft && <article className="m-5 rounded-lg border border-line bg-canvas p-4"><div className="flex items-center justify-between gap-3"><strong className="text-sm">Order for {draft.supplier}</strong><button className={button} onClick={() => setDraft(null)}>Close</button></div><pre className="mt-3 text-sm whitespace-pre-wrap">{draft.text}</pre><p className="text-sm text-muted">WhatsApp will open with this draft. It will not be sent automatically.</p><div className="row-actions"><a className={primary} href={draft.wa_link!} target="_blank" rel="noreferrer" onClick={() => setWhatsappOpened(true)}>Send on WhatsApp</a><button className={button} disabled={!whatsappOpened || whatsappSent} onClick={() => setWhatsappSent(true)}>{whatsappSent ? 'Marked sent' : 'I sent it'}</button></div></article>}
  </section>
}
