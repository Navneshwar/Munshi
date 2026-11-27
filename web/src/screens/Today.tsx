import { useEffect, useState } from 'react'
import { getBriefing, getOrderDraft, type Briefing } from '../api'

export default function Today() {
  const [data, setData] = useState<Briefing | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [orderError, setOrderError] = useState('')
  async function refresh() { setBusy(true); setError(''); try { setData(await getBriefing()) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load briefing.') } finally { setBusy(false) } }
  useEffect(() => { void refresh() }, [])
  async function openOrder(id: number) { setOrderError(''); try { const draft = await getOrderDraft(id); if (!draft.wa_link) { setOrderError('No order draft is available for this supplier.'); return } window.open(draft.wa_link, '_blank', 'noopener,noreferrer') } catch (e) { setOrderError(e instanceof Error ? e.message : 'Could not prepare the order.') } }
  return <section className="data-screen"><div className="screen-heading"><div><span className="eyebrow">SHOP BRIEFING</span><h2>Today</h2><p>{new Intl.DateTimeFormat('en-IN', { dateStyle: 'full' }).format(new Date())}</p></div><button className="refresh" onClick={() => void refresh()} disabled={busy}>Refresh</button></div>
    {busy && !data && <State text="Loading your briefing…"/>}{error && <State text={error} error onRetry={() => void refresh()}/>}
    {data && <><article className="reply-card"><p className="tanglish">{data.reply_ta}</p><p className="translation">{data.reply_en}</p></article><div className="summary-grid"><Metric label="Low stock" value={data.low_stock.length}/><Metric label="Waiting customers" value={data.turned_away.length}/><Metric label="Known request value" value={`₹${data.turned_away_value_inr}`} /></div>
      <Section title="Needs reorder" empty={!data.low_stock.length}>{data.low_stock.map(item => <div className="data-row" key={item.id}><strong>{item.label}</strong><span>{item.total} {item.unit} total · level {item.reorder_level}</span></div>)}</Section>
      <Section title="Turned away" empty={!data.turned_away.length}>{data.turned_away.map(item => <div className="data-row" key={item.id}><strong>{item.customer || 'Customer'} · {item.item} {item.size}</strong><span>{item.count} requested · {item.value_inr == null ? 'Value unknown' : `₹${item.value_inr}`}</span></div>)}</Section>
      <Section title="Callbacks" empty={!data.callbacks.length}>{data.callbacks.map(item => <div className="data-row" key={item.id}><strong>{item.customer || 'Customer'} · {item.item}</strong><span>{item.reply_en}</span></div>)}</Section>
      <Section title="Supplier orders" empty={!data.reorder.length}>{data.reorder.map(order => <div className="data-row" key={order.supplier_id}><strong>{order.supplier}</strong><span>{order.lines.map(line => `${line.label}: ${line.qty} ${line.unit}`).join(' · ')}</span><button className="small-action" onClick={() => void openOrder(order.supplier_id)}>Prepare WhatsApp order</button></div>)}</Section>{orderError && <State text={orderError} error/>}</>}
  </section>
}
function Metric({ label, value }: { label: string; value: string | number }) { return <div className="metric"><span>{label}</span><strong>{value}</strong></div> }
function State({ text, error, onRetry }: { text: string; error?: boolean; onRetry?: () => void }) { return <div className={error ? 'error-card' : 'status-card'} role={error ? 'alert' : undefined}>{text}{onRetry && <button onClick={onRetry}>Try again</button>}</div> }
function Section({ title, empty, children }: { title: string; empty: boolean; children: React.ReactNode }) { return <section className="data-section"><h3>{title}</h3>{empty ? <p className="empty-note">Nothing to show.</p> : children}</section> }
