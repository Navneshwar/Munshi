import { useEffect, useState } from 'react'
import SupplierOrders from './SupplierOrders'
import { getBriefing, getInventoryAttention, type AttentionItem, type Briefing, type RequestItem } from '../api'

type Page = 'Billing' | 'Stock' | 'Requests' | 'People' | 'Business'
type Insight = 'stock' | 'waiting' | 'callbacks'
type Row = { key: string; title: string; detail: string }

export default function Dashboard({ onNavigate, onTalk }: { onNavigate: (page: Page) => void; onTalk: () => void }) {
  const [briefing, setBriefing] = useState<Briefing | null>(null)
  const [attention, setAttention] = useState<AttentionItem[]>([])
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [insight, setInsight] = useState<Insight>('stock')
  const [showMore, setShowMore] = useState(false)
  const [showMoreActivity, setShowMoreActivity] = useState(false)

  async function refresh() {
    setBusy(true); setError('')
    try {
      const [summary, rows] = await Promise.all([getBriefing(), getInventoryAttention()])
      setBriefing(summary); setAttention(rows)
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load the dashboard.') }
    finally { setBusy(false) }
  }
  useEffect(() => { void refresh() }, [])

  const insights: Record<Insight, { label: string; count: number }> = {
    stock: { label: 'Stock actions', count: attention.length },
    waiting: { label: 'Waiting customers', count: briefing?.turned_away.length ?? 0 },
    callbacks: { label: 'Callbacks', count: briefing?.callbacks.length ?? 0 },
  }
  const rows = briefing ? insightRows(insight, briefing, attention) : []
  const visibleRows = showMore ? rows : rows.slice(0, 3)
  const activity = briefing?.recent_activity ?? []
  const overview = [
    ['Sales today', briefing?.sales_today_inr == null ? 'Unavailable' : `₹${briefing.sales_today_inr.toLocaleString('en-IN')}`],
    ['Waiting customers', String(briefing?.turned_away.length ?? 0)],
    ['Callbacks ready', String(briefing?.callbacks.length ?? 0)],
    ['Stock actions', String(attention.length)],
  ]

  return <section className="data-screen dashboard-screen">
    <div className="screen-heading"><div><span className="eyebrow">SHOP OVERVIEW</span><h2>Home</h2><p>{new Intl.DateTimeFormat('en-IN', { dateStyle: 'full' }).format(new Date())}</p></div><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div>
    {busy && !briefing && <p className="status-card">Loading your shop overview…</p>}
    {error && <div className="error-card" role="alert">{error} <button onClick={() => void refresh()}>Try again</button></div>}
    {briefing && <>
      <div className="dashboard-overview" aria-label="Shop overview metrics">
        {overview.map(([label, value]) => <article className="dashboard-overview-card" key={label}><span>{label}</span><strong>{value}</strong></article>)}
      </div>
      <section className="dashboard-sales">
        <div className="sales-total"><span>Completed sales today</span><strong>{briefing.sales_today_inr == null ? 'Unavailable' : `₹${briefing.sales_today_inr.toLocaleString('en-IN')}`}</strong>
          {briefing.sales_yesterday_inr != null && <span>Yesterday ₹{briefing.sales_yesterday_inr.toLocaleString('en-IN')}{briefing.sales_change_percent == null ? '' : ` · ${briefing.sales_change_percent > 0 ? '+' : ''}${briefing.sales_change_percent}%`}</span>}
        </div>
        {briefing.sales_last_7_days?.length ? <div className="sales-chart" role="img" aria-label="Completed sales over the last seven days">{briefing.sales_last_7_days.map(day => {
          const max = Math.max(...briefing.sales_last_7_days!.map(d => d.sales_inr), 1)
          return <div className="sales-day" key={day.date} title={`${day.date}: ₹${day.sales_inr.toLocaleString('en-IN')}`}><span className="sales-bar" style={{ height: `${Math.max(day.sales_inr ? 8 : 2, day.sales_inr / max * 100)}%` }} /><small>{new Date(`${day.date}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'short' })}</small></div>
        })}</div> : <p className="empty-note">Sales trend is unavailable.</p>}
      </section>
      <div className="quick-actions"><button onClick={() => onNavigate('Billing')}>New bill</button><button onClick={() => onNavigate('Stock')}>Receive stock</button><button onClick={() => onNavigate('Stock')}>Add product</button><button onClick={() => onNavigate('Requests')}>View requests</button><button onClick={() => onNavigate('People')}>People</button><button onClick={onTalk}>Talk to Munshi</button></div>
      <section className="data-section dashboard-activity">
        <div className="dashboard-section-heading"><h3>Recent activity</h3></div>
        {activity.length ? activity.slice(0, showMoreActivity ? activity.length : 3).map((event, index) => <article className="data-row" key={`${event.type}-${event.created_at}-${index}`}><strong>{event.description}</strong><span>{event.total_inr == null ? '' : `₹${event.total_inr.toLocaleString('en-IN')} · `}{new Date(event.created_at.endsWith('Z') ? event.created_at : `${event.created_at}Z`).toLocaleString('en-IN')}</span></article>) : <p className="empty-note">No recent sales or stock activity.</p>}
        {activity.length > 3 && <button className="view-more" onClick={() => setShowMoreActivity(value => !value)}>{showMoreActivity ? 'View less' : `View more (${activity.length - 3})`}</button>}
      </section>
      <SupplierOrders orders={briefing.reorder}/>
      <section className="dashboard-insights" aria-label="Shop follow-ups">
        <div className="dashboard-tabs" role="tablist" aria-label="Customer and stock summaries">{(Object.keys(insights) as Insight[]).map(key => <button key={key} role="tab" aria-selected={insight === key} onClick={() => { setInsight(key); setShowMore(false) }}><span>{insights[key].label}</span><strong>{insights[key].count}</strong></button>)}</div>
        <div className="dashboard-insight-panel" role="tabpanel">
          <div className="dashboard-section-heading"><h3>{insight === 'waiting' ? 'Customer requests' : insights[insight].label}</h3>{insight !== 'stock' && <button className="inline-action" onClick={() => onNavigate('Requests')}>Open requests</button>}</div>
          {busy && !briefing && <p className="status-card">Loading…</p>}
          {!busy && !error && rows.length === 0 && <p className="empty-note">{insight === 'stock' ? 'No stock actions right now.' : insight === 'waiting' ? 'No customers are waiting for stock.' : 'No callbacks are due.'}</p>}
          {visibleRows.map(row => <article className="data-row" key={row.key}><strong>{row.title}</strong><span>{row.detail}</span></article>)}
          {rows.length > 3 && <button className="view-more" onClick={() => setShowMore(value => !value)}>{showMore ? 'View less' : `View more (${rows.length - 3})`}</button>}
        </div>
      </section>
    </>}
  </section>
}

function insightRows(insight: Insight, briefing: Briefing, attention: AttentionItem[]): Row[] {
  if (insight === 'stock') return attention.map(item => ({ key: String(item.id), title: item.label, detail: stockAction(item) }))
  const requests: RequestItem[] = insight === 'waiting' ? briefing.turned_away : briefing.callbacks
  return requests.map(item => ({ key: String(item.id), title: `${item.customer || 'Customer'} · ${item.item}`, detail: `${item.count} requested · ${item.value_inr == null ? 'Value unknown' : `₹${item.value_inr}`}${insight === 'callbacks' && item.customer_phone ? ` · ${item.customer_phone}` : ''}` }))
}

function stockAction(item: AttentionItem) {
  if (item.recommended_action === 'both') return `Restock showcase and reorder · ${item.showcase_restock_qty} + ${item.supplier_reorder_qty}`
  if (item.recommended_action === 'bring_from_godown') return `Move ${item.showcase_restock_qty} from godown`
  if (item.recommended_action === 'reorder_from_supplier') return `Reorder ${item.supplier_reorder_qty} from supplier`
  return 'Review stock'
}
