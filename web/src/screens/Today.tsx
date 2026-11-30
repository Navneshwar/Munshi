import { useEffect, useState } from 'react'
import { getBriefing, getOrderDraft, type Briefing, type OrderDraft, type SupplierOrder } from '../api'

export default function Today() {
  const [data, setData] = useState<Briefing | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function refresh() { setBusy(true); setError(''); try { setData(await getBriefing()) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load briefing.') } finally { setBusy(false) } }
  useEffect(() => { void refresh() }, [])
  return <section className="data-screen"><div className="screen-heading"><div><span className="eyebrow">SHOP BRIEFING</span><h2>Today</h2><p>{new Intl.DateTimeFormat('en-IN', { dateStyle: 'full' }).format(new Date())}</p></div><button className="refresh" onClick={() => void refresh()} disabled={busy}>Refresh</button></div>
    {busy && !data && <State text="Loading your briefing…"/>}{error && <State text={error} error onRetry={() => void refresh()}/>}
      {data && <><article className="reply-card"><p className="tanglish">{data.reply_ta}</p><p className="translation">{data.reply_en}</p></article><div className="summary-grid"><Metric label="Low stock" value={data.low_stock.length}/><Metric label="Waiting customers" value={data.turned_away.length}/><Metric label="Known request value" value={`₹${data.turned_away_value_inr}`} /></div>{data.turned_away_unknown_count > 0 && <p className="empty-note">Value is not known for {data.turned_away_unknown_count} request{data.turned_away_unknown_count === 1 ? '' : 's'}.</p>}
      <Section title="Needs reorder" empty={!data.low_stock.length}>{data.low_stock.map(item => <div className="data-row" key={item.id}><strong>{item.label}</strong><span>{item.total} {item.unit} total · level {item.reorder_level}</span></div>)}</Section>
      <Section title="Turned away" empty={!data.turned_away.length}>{data.turned_away.map(item => <div className="data-row" key={item.id}><strong>{item.customer || 'Customer'} · {item.item} {item.size}</strong><span>{item.count} requested · {item.value_inr == null ? 'Value unknown' : `₹${item.value_inr}`}</span></div>)}</Section>
      <Section title="Callbacks" empty={!data.callbacks.length}>{data.callbacks.map(item => <div className="data-row" key={item.id}><strong>{item.customer || 'Customer'} · {item.item}</strong><span>{item.reply_en}</span><span className="callback-status">Ready to call</span></div>)}</Section>
      <SupplierOrders orders={data.reorder}/></>}
  </section>
}
function Metric({ label, value }: { label: string; value: string | number }) { return <div className="metric"><span>{label}</span><strong>{value}</strong></div> }
function State({ text, error, onRetry }: { text: string; error?: boolean; onRetry?: () => void }) { return <div className={error ? 'error-card' : 'status-card'} role={error ? 'alert' : undefined}>{text}{onRetry && <button onClick={onRetry}>Try again</button>}</div> }
function Section({ title, empty, children }: { title: string; empty: boolean; children: React.ReactNode }) { return <section className="data-section"><h3>{title}</h3>{empty ? <p className="empty-note">Nothing to show.</p> : children}</section> }

// Shared by Today and Home: supplier-wise reorder cards that open a prefilled WhatsApp draft.
export function SupplierOrders({ orders }: { orders: SupplierOrder[] }) {
  const [orderError, setOrderError] = useState('')
  const [orderDraft, setOrderDraft] = useState<OrderDraft | null>(null)
  const [orderBusy, setOrderBusy] = useState(false)
  async function prepareOrder(id: number) {
    setOrderError('')
    setOrderDraft(null)
    setOrderBusy(true)
    try {
      const draft = await getOrderDraft(id)
      if (!draft.text || !draft.wa_link) { setOrderError(`There is nothing to order from ${draft.supplier} right now.`); return }
      setOrderDraft(draft)
    } catch (e) { setOrderError(e instanceof Error ? e.message : 'Could not prepare the order.') }
    finally { setOrderBusy(false) }
  }
  return <><Section title="Supplier orders" empty={!orders.length}>{orders.map(order => <div className="data-row" key={order.supplier_id}><strong>{order.supplier}</strong><span>{order.lines.map(line => `${line.label}: ${line.qty} ${line.unit}`).join(' · ')}</span><button className="small-action" disabled={orderBusy} onClick={() => void prepareOrder(order.supplier_id)}>{orderBusy ? 'Preparing draft…' : 'Send on WhatsApp'}</button></div>)}</Section>{orderError && <State text={orderError} error/>}{orderDraft && <article className="data-card order-draft"><div className="card-top"><strong>Order for {orderDraft.supplier}</strong><button className="inline-action" onClick={() => setOrderDraft(null)}>Close</button></div><pre>{orderDraft.text}</pre><p>WhatsApp will open with this draft. It will not be sent automatically.</p><a className="primary-action" href={orderDraft.wa_link!} target="_blank" rel="noreferrer">Open WhatsApp</a></article>}</>
}
