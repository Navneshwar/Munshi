import { useEffect, useState } from 'react'
import SupplierOrders from './SupplierOrders'
import { getBriefing, getInventoryAttention, getReminders, parseApiDate, type AttentionItem, type Briefing, type Reminder, type RequestItem } from '../api'

type Page = 'Billing' | 'Stock' | 'Requests' | 'People' | 'Business' | 'Transactions' | 'Reminders'
type Insight = 'stock' | 'waiting' | 'callbacks'
type Row = { key: string; title: string; detail: string }

export default function Dashboard({ onNavigate }: { onNavigate: (page: Page) => void }) {
  const [briefing, setBriefing] = useState<Briefing | null>(null)
  const [attention, setAttention] = useState<AttentionItem[]>([])
  const [reminders, setReminders] = useState<Reminder[]>([])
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
  useEffect(() => { void getReminders('active').then(setReminders).catch(() => setReminders([])) }, [])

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
      <div className="dashboard-primary-grid">
        <section className="dashboard-sales">
          <div className="dashboard-section-heading"><div><h3>Sales overview</h3><span>Completed sales for the last 7 days</span></div><button className="inline-action" onClick={() => onNavigate('Business')}>View insights</button></div>
          <div className="sales-total"><span>Sales today</span><strong>{briefing.sales_today_inr == null ? 'Unavailable' : `₹${briefing.sales_today_inr.toLocaleString('en-IN')}`}</strong>
            {briefing.sales_yesterday_inr != null && <span>Yesterday ₹{briefing.sales_yesterday_inr.toLocaleString('en-IN')}{briefing.sales_change_percent == null ? '' : ` · ${briefing.sales_change_percent > 0 ? '+' : ''}${briefing.sales_change_percent}%`}</span>}
          </div>
          {briefing.sales_last_7_days?.length && briefing.sales_last_7_days.some(day => day.sales_inr > 0) ? <div className="sales-chart" role="img" aria-label="Completed sales over the last seven days">{briefing.sales_last_7_days.map(day => {
            const max = Math.max(...briefing.sales_last_7_days!.map(d => d.sales_inr), 1)
            return <div className="sales-day" key={day.date} title={`${day.date}: ₹${day.sales_inr.toLocaleString('en-IN')}`}><span className="sales-bar" style={{ height: `${Math.max(day.sales_inr ? 8 : 2, day.sales_inr / max * 100)}%` }} /><small>{new Date(`${day.date}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'short' })}</small></div>
          })}</div> : <p className="empty-note">{briefing.sales_last_7_days?.length ? 'No completed sales in the last seven days. The chart will appear when recorded sales are available.' : 'Sales trend is unavailable.'}</p>}
        </section>
        <section className="dashboard-quick-actions">
          <div className="dashboard-section-heading"><h3>Quick actions</h3></div>
          <button aria-label="New bill" onClick={() => onNavigate('Billing')}><span>New bill</span><small>Create a cash or credit bill</small><b aria-hidden="true">›</b></button>
          <button aria-label="Receive stock" onClick={() => onNavigate('Stock')}><span>Receive stock</span><small>Record incoming stock</small><b aria-hidden="true">›</b></button>
          <button aria-label="Add product" onClick={() => onNavigate('Stock')}><span>Add product</span><small>Open inventory catalogue</small><b aria-hidden="true">›</b></button>
          <button aria-label="Add customer or supplier" onClick={() => onNavigate('People')}><span>Add customer or supplier</span><small>Manage shop contacts</small><b aria-hidden="true">›</b></button>
        </section>
      </div>
      <div className="dashboard-secondary-grid">
        <section className="data-section dashboard-low-stock">
          <div className="dashboard-section-heading"><h3>Low stock alerts</h3><button className="inline-action" onClick={() => onNavigate('Stock')}>View inventory ›</button></div>
          {briefing.low_stock.length ? <div className="dashboard-table-wrap"><table className="dashboard-table"><thead><tr><th>Product</th><th>In stock</th><th>Threshold</th></tr></thead><tbody>{briefing.low_stock.slice(0, 5).map(item => <tr key={item.id}><th scope="row">{item.label}</th><td>{item.total} {item.unit}</td><td>{item.reorder_level} {item.unit}</td></tr>)}</tbody></table></div> : <p className="empty-note">No low stock items.</p>}
        </section>
        <section className="data-section dashboard-reminders">
          <div className="dashboard-section-heading"><h3>Upcoming reminders</h3><button className="inline-action" onClick={() => onNavigate('Reminders')}>View all ›</button></div>
          {reminders.length ? reminders.slice(0, 4).map(reminder => <article className="dashboard-list-row" key={reminder.id}><span className="dashboard-list-icon" aria-hidden="true"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8"/><path d="M12 7v5l3 2"/></svg></span><div><strong>{reminder.reason}</strong><small>{new Date(reminder.due_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}</small></div><span className="status-chip">{reminder.is_due ? 'Today' : 'Upcoming'}</span></article>) : <p className="empty-note">No active reminders.</p>}
        </section>
      </div>
      <div className="dashboard-tertiary-grid">
        <section className="data-section dashboard-activity">
          <div className="dashboard-section-heading"><h3>Recent business activity</h3><button className="inline-action" onClick={() => onNavigate('Transactions' as Page)}>View transactions ›</button></div>
          {activity.length ? activity.slice(0, showMoreActivity ? activity.length : 3).map((event, index) => <article className="dashboard-list-row" key={`${event.type}-${event.created_at}-${index}`}><span className="dashboard-list-icon" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M5 17 10 12l3 3 6-7"/><path d="M14 8h5v5"/></svg></span><div><strong>{event.description}</strong><small>{parseApiDate(event.created_at).toLocaleString('en-IN')}</small></div><span className="dashboard-activity-total">{event.total_inr == null ? '' : `₹${event.total_inr.toLocaleString('en-IN')}`}</span></article>) : <p className="empty-note">No recent sales or stock activity.</p>}
          {activity.length > 3 && <button className="view-more" onClick={() => setShowMoreActivity(value => !value)}>{showMoreActivity ? 'View less' : `View more (${activity.length - 3})`}</button>}
        </section>
        <SupplierOrders orders={briefing.reorder}/>
      </div>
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
