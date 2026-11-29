import { useEffect, useState } from 'react'
import { getBriefing, getInventoryAttention, type AttentionItem, type Briefing } from '../api'

type Page = 'Billing' | 'Stock' | 'Requests' | 'People'
export default function Dashboard({ onNavigate, onTalk }: { onNavigate: (page: Page) => void; onTalk: () => void }) {
  const [briefing, setBriefing] = useState<Briefing | null>(null)
  const [attention, setAttention] = useState<AttentionItem[]>([])
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  async function refresh() {
    setBusy(true); setError('')
    try {
      const [summary, rows] = await Promise.all([getBriefing(), getInventoryAttention()])
      setBriefing(summary); setAttention(rows)
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load the dashboard.') }
    finally { setBusy(false) }
  }
  useEffect(() => { void refresh() }, [])

  return <section className="data-screen dashboard-screen">
    <div className="screen-heading"><div><span className="eyebrow">SHOP OVERVIEW</span><h2>Home</h2><p>{new Intl.DateTimeFormat('en-IN', { dateStyle: 'full' }).format(new Date())}</p></div><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div>
    {busy && !briefing && <p className="status-card">Loading your shop overview…</p>}
    {error && <div className="error-card" role="alert">{error} <button onClick={() => void refresh()}>Try again</button></div>}
    {briefing && <>
      <section className="dashboard-sales">
        <div className="sales-total"><span>Completed sales today</span><strong>{briefing.sales_today_inr == null ? 'Unavailable' : `₹${briefing.sales_today_inr.toLocaleString('en-IN')}`}</strong>
          {briefing.sales_yesterday_inr != null && <span>Yesterday ₹{briefing.sales_yesterday_inr.toLocaleString('en-IN')}{briefing.sales_change_percent == null ? '' : ` · ${briefing.sales_change_percent > 0 ? '+' : ''}${briefing.sales_change_percent}%`}</span>}
        </div>
        {briefing.sales_last_7_days?.length ? <div className="sales-chart" role="img" aria-label="Completed sales over the last seven days">{briefing.sales_last_7_days.map(day => {
          const max = Math.max(...briefing.sales_last_7_days!.map(d => d.sales_inr), 1)
          return <div className="sales-day" key={day.date} title={`${day.date}: ₹${day.sales_inr.toLocaleString('en-IN')}`}><span className="sales-bar" style={{ height: `${Math.max(day.sales_inr ? 8 : 2, day.sales_inr / max * 100)}%` }} /><small>{new Date(`${day.date}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'short' })}</small></div>
        })}</div> : <p className="empty-note">Sales trend is unavailable.</p>}
      </section>
      <div className="summary-grid"><Metric label="Stock actions" value={attention.length} /><Metric label="Waiting customers" value={briefing.turned_away?.length ?? 0} /><Metric label="Callbacks" value={briefing.callbacks?.length ?? 0} /></div>
      <div className="quick-actions"><button onClick={() => onNavigate('Billing')}>New bill</button><button onClick={() => onNavigate('Stock')}>Receive stock</button><button onClick={() => onNavigate('Stock')}>Add product</button><button onClick={() => onNavigate('Requests')}>View requests</button><button onClick={() => onNavigate('People')}>People</button><button onClick={onTalk}>Talk to Munshi</button></div>
      <section className="data-section"><h3>Stock needing attention</h3>{attention.length ? attention.map(item => <article className="data-row" key={item.id}><strong>{item.label}</strong><span>{item.recommended_action === 'both' ? 'Restock showcase and reorder' : item.recommended_action === 'bring_from_godown' ? `Move ${item.showcase_restock_qty} from godown` : item.recommended_action === 'reorder_from_supplier' ? `Reorder ${item.supplier_reorder_qty} from supplier` : 'Review stock'}</span></article>) : <p className="empty-note">No stock actions currently recommended.</p>}</section>
      <section className="data-section"><h3>Recent activity</h3>{briefing.recent_activity?.length ? briefing.recent_activity.map((event, index) => <article className="data-row" key={`${event.type}-${event.created_at}-${index}`}><strong>{event.description}</strong><span>{event.total_inr == null ? '' : `₹${event.total_inr.toLocaleString('en-IN')} · `}{new Date(event.created_at.endsWith('Z') ? event.created_at : `${event.created_at}Z`).toLocaleString('en-IN')}</span></article>) : <p className="empty-note">No recent sales or stock activity.</p>}</section>
      <section className="data-section"><h3>Customer requests</h3>{briefing.turned_away?.length ? briefing.turned_away.slice(0, 5).map(item => <article className="data-row" key={item.id}><strong>{item.customer || 'Customer'} · {item.item}</strong><span>{item.count} requested · {item.value_inr == null ? 'Value unknown' : `₹${item.value_inr}`}</span></article>) : <p className="empty-note">No waiting requests.</p>}</section>
    </>}
  </section>
}
function Metric({ label, value }: { label: string; value: string | number }) { return <div className="metric"><span>{label}</span><strong>{value}</strong></div> }
