import { useEffect, useState } from 'react'
import SupplierOrders from './SupplierOrders'
import { getBriefing, getInventoryAttention, getPurchases, getReminders, getSalesInsights, getSettings, parseApiDate, type AttentionItem, type Briefing, type Reminder, type RequestItem } from '../api'
import { Badge, CardHeader, Icon, card, money, screen, textLink } from '../components/ui'

type Page = 'Billing' | 'Stock' | 'Requests' | 'Customers' | 'Business' | 'Transactions' | 'Reminders' | 'Purchases' | 'Catalogue'
type Insight = 'stock' | 'waiting' | 'callbacks'
type Row = { key: string; title: string; detail: string }
type Day = { date: string; sales_inr: number }

const dateKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const shortDate = (key: string) => new Date(`${key}T12:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
const compact = (value: number) => value >= 100000 ? `${+(value / 100000).toFixed(2)}L` : value >= 1000 ? `${+(value / 1000).toFixed(1)}k` : `${value}`
const greeting = () => { const hour = new Date().getHours(); return hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening' }

// Fill every day of the period so days without sales show as ₹0 instead of disappearing.
function lastDays(days: number, rows: Day[]): Day[] {
  const today = new Date()
  return Array.from({ length: days }, (_, i) => {
    const date = dateKey(new Date(today.getFullYear(), today.getMonth(), today.getDate() - (days - 1 - i)))
    return { date, sales_inr: rows.find(row => row.date === date)?.sales_inr ?? 0 }
  })
}

function SalesGraph({ week }: { week: Day[] }) {
  const [period, setPeriod] = useState<'Weekly' | 'Monthly'>('Weekly')
  const [month, setMonth] = useState<Day[] | null>(null)
  const [monthError, setMonthError] = useState('')
  const [active, setActive] = useState<number | null>(null)
  useEffect(() => {
    if (period !== 'Monthly' || month) return
    getSalesInsights(30).then(data => setMonth(lastDays(30, data.sales_by_day))).catch(reason => setMonthError(reason instanceof Error ? reason.message : 'Monthly sales are unavailable.'))
  }, [period, month])
  const days = period === 'Weekly' ? lastDays(7, week) : month
  const total = days?.reduce((sum, day) => sum + day.sales_inr, 0) ?? 0
  const step = Math.max(500, Math.ceil(Math.max(0, ...(days ?? []).map(d => d.sales_inr)) / 2000) * 500)
  const x = (i: number) => days && days.length > 1 ? 3 + 94 * i / (days.length - 1) : 50
  const y = (amount: number) => 100 - amount / (4 * step) * 100
  const points = (days ?? []).map((day, i) => `${x(i)},${y(day.sales_inr)}`)
  const activeDay = active === null || !days ? null : days[active]
  const labels = days ? (period === 'Weekly' ? days.map((_, i) => i) : [0, 5, 10, 15, 20, 25, days.length - 1]) : []
  return <section className={`${card} px-5 pt-5 pb-4 sm:px-6`}>
    <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
      <div><h2 className="m-0 text-[17px] font-bold tracking-[-.3px]">Sales overview</h2><p className="mt-1 mb-0 text-sm text-muted">Completed sales for the {period === 'Weekly' ? 'last 7 days' : 'last 30 days'}</p></div>
      <div role="group" aria-label="Sales period" className="inline-flex gap-0.5 rounded-[9px] border border-line bg-[#f3f6f3] p-0.5">{(['Weekly', 'Monthly'] as const).map(option => <button key={option} type="button" aria-pressed={period === option} onClick={() => { setPeriod(option); setActive(null) }} className={`min-h-11 rounded-[7px] border-0 px-3.5 text-sm font-semibold ${option === period ? 'bg-white text-pine shadow-[0_1px_3px_#23442d26]' : 'bg-transparent text-muted hover:bg-mint'}`}>{option}</button>)}</div>
    </div>
    {!days ? <p className="mt-5 text-sm text-muted">{monthError || 'Loading monthly sales…'}</p> : <>
      <div className="mt-5"><div className="text-sm font-medium text-muted">{period === 'Weekly' ? 'Last 7 days total' : 'Last 30 days total'}</div><div className="mt-0.5 text-[30px] leading-tight font-bold tracking-[-1.1px] tabular-nums" aria-live="polite">{money(total)}</div></div>
      {total === 0 && <p className="mt-2 mb-0 text-sm text-muted">No completed sales in this period yet.</p>}
      <div className="mt-5 grid grid-cols-[47px_minmax(0,1fr)] text-xs text-muted">
        <div className="relative h-[154px] sm:h-[169px]" aria-hidden="true">{[4, 3, 2, 1, 0].map(n => <span key={n} style={{ top: `${100 - n * 25}%` }} className="absolute right-2 -translate-y-1/2 whitespace-nowrap">₹{compact(n * step)}</span>)}</div>
        <div>
          <div className="relative h-[154px] sm:h-[169px]" onMouseLeave={() => setActive(null)}>
            {[0, 25, 50, 75, 100].map(n => <div key={n} className="absolute inset-x-0 border-t border-[#e7ece8]" style={{ top: `${n}%` }} />)}
            <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none" className="pointer-events-none absolute inset-0 size-full overflow-visible">
              <polygon points={`${x(0)},100 ${points.join(' ')} ${x(days.length - 1)},100`} fill="#edf5ef" fillOpacity=".8" />
              <polyline points={points.join(' ')} vectorEffect="non-scaling-stroke" fill="none" stroke="#397750" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
            </svg>
            {days.map((day, i) => <button key={day.date} type="button" aria-label={`${shortDate(day.date)}: ${money(day.sales_inr)}`} onFocus={() => setActive(i)} onBlur={() => setActive(null)} onMouseEnter={() => setActive(i)} onClick={() => setActive(i)} style={{ left: `${x(i)}%`, top: `${y(day.sales_inr)}%` }} className={`absolute grid size-11 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border-0 bg-transparent p-0 ${active === i ? 'z-10' : ''}`}><span className={`rounded-full border-2 border-white bg-[#397750] ${active === i ? 'size-3.5 ring-2 ring-[#bcd8c4]' : period === 'Weekly' ? 'size-2.5' : 'size-2'}`} /></button>)}
            {activeDay && <div role="status" className="pointer-events-none absolute z-20 min-w-[95px] rounded-lg border border-line bg-white px-2.5 py-1.5 text-left shadow-md" style={{ left: `clamp(48px, ${x(active!)}%, calc(100% - 48px))`, top: `${y(activeDay.sales_inr)}%`, transform: y(activeDay.sales_inr) > 36 ? 'translate(-50%, calc(-100% - 12px))' : 'translate(-50%, 14px)' }}><div>{shortDate(activeDay.date)}</div><div className="mt-0.5 font-bold text-ink">{money(activeDay.sales_inr)}</div></div>}
          </div>
          <div className="relative mt-3 h-5" aria-hidden="true">{labels.map((i, index) => <span key={i} style={{ left: `${x(i)}%` }} className={`absolute -translate-x-1/2 whitespace-nowrap ${period === 'Monthly' && index % 2 === 1 ? 'hidden sm:inline' : ''}`}>{period === 'Weekly' ? new Date(`${days[i].date}T12:00:00`).toLocaleDateString('en-IN', { weekday: 'short' }) : new Date(`${days[i].date}T12:00:00`).getDate()}</span>)}</div>
        </div>
      </div>
    </>}
  </section>
}

export default function Dashboard({ onNavigate }: { onNavigate: (page: Page) => void }) {
  const [briefing, setBriefing] = useState<Briefing | null>(null)
  const [attention, setAttention] = useState<AttentionItem[]>([])
  const [reminders, setReminders] = useState<Reminder[]>([])
  const [purchasesToday, setPurchasesToday] = useState<number | null>(null)
  const [shopName, setShopName] = useState('')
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
    // Secondary cards: a failure here only marks that card unavailable.
    getReminders('active').then(setReminders).catch(() => setReminders([]))
    getPurchases().then(bills => setPurchasesToday(bills.filter(bill => bill.status === 'posted' && bill.bill_date === dateKey(new Date())).reduce((sum, bill) => sum + bill.grand_total, 0))).catch(() => setPurchasesToday(null))
  }
  useEffect(() => { void refresh() }, [])
  useEffect(() => { void getSettings().then(settings => setShopName(settings.shop_name)).catch(() => setShopName('')) }, [])

  const insights: Record<Insight, { label: string; count: number }> = {
    stock: { label: 'Stock actions', count: attention.length },
    waiting: { label: 'Waiting customers', count: briefing?.turned_away.length ?? 0 },
    callbacks: { label: 'Callbacks', count: briefing?.callbacks.length ?? 0 },
  }
  const rows = briefing ? insightRows(insight, briefing, attention) : []
  const visibleRows = showMore ? rows : rows.slice(0, 3)
  const activity = briefing?.recent_activity ?? []
  const turnedAwayValue = briefing ? `${money(briefing.turned_away_value_inr)} turned away${briefing.turned_away_unknown_count ? ` · ${briefing.turned_away_unknown_count} unpriced` : ''}` : ''
  const metrics: [string, string, string, string][] = briefing ? [
    ['Today’s sales', briefing.sales_today_inr == null ? 'Unavailable' : money(briefing.sales_today_inr), briefing.sales_yesterday_inr == null ? 'Completed bills' : `Yesterday ${money(briefing.sales_yesterday_inr)}${briefing.sales_change_percent == null ? '' : ` · ${briefing.sales_change_percent > 0 ? '+' : ''}${briefing.sales_change_percent}%`}`, 'trend'],
    ['Today’s purchases', purchasesToday == null ? 'Unavailable' : money(purchasesToday), 'Posted purchase bills', 'bag'],
    ['Waiting customers', String(briefing.turned_away.length), turnedAwayValue, 'users'],
    ['Callbacks ready', String(briefing.callbacks.length), 'Stock has arrived', 'bell'],
    ['Stock actions', String(attention.length), 'Restock or reorder', 'layers'],
  ] : []
  const actions = [
    { title: 'New sale', note: 'Create a bill for the counter', icon: 'plus', page: 'Billing' as const },
    { title: 'Receive purchase', note: 'Record a supplier bill', icon: 'truck', page: 'Purchases' as const },
    { title: 'Add product', note: 'Create a catalogue item', icon: 'box', page: 'Catalogue' as const },
    { title: 'Add customer', note: 'Create a customer account', icon: 'users', page: 'Customers' as const },
  ]
  const link = (name: string, page: Page) => <button className={`${textLink} border-0 bg-transparent p-0`} onClick={() => onNavigate(page)}>{name}<Icon name="chevron" size={15} /></button>

  return <section className={screen}>
    <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
      <div><h1 className="m-0 text-[30px] leading-tight font-bold tracking-[-1.05px] sm:text-[34px]">{greeting()}</h1><p className="mt-1.5 mb-0 text-sm text-muted sm:text-[15px]">Here’s what’s happening at {shopName || 'your shop'} today.</p></div>
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="flex min-h-11 items-center gap-2.5 rounded-lg border border-line bg-white px-3.5 text-sm font-semibold text-muted"><Icon name="calendar" size={17} className="text-pine" />{new Date().toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })}</div>
        <button className="inline-flex min-h-11 items-center rounded-lg border border-line bg-white px-4 text-sm font-semibold text-pine hover:bg-canvas disabled:opacity-50" disabled={busy} onClick={() => void refresh()}>Refresh</button>
      </div>
    </div>
    {busy && !briefing && <p className={`${card} p-5 text-sm text-muted`}>Loading your shop overview…</p>}
    {error && <div className="mb-5 rounded-lg bg-[#fbf0df] p-3 text-sm font-medium text-[#724616]" role="alert">{error} <button className={`${textLink} border-0 bg-transparent p-0`} onClick={() => void refresh()}>Try again</button></div>}
    {briefing && <>
      <div className="mb-5 grid grid-cols-[repeat(auto-fit,minmax(min(100%,180px),1fr))] gap-3.5" aria-label="Shop overview metrics">
        {metrics.map(([title, value, note, icon]) => <section key={title} className={`${card} px-4 py-3.5`}>
          <div className="flex min-h-9 items-center gap-2.5"><span className="grid size-8 shrink-0 place-items-center rounded-lg bg-mint text-pine"><Icon name={icon} size={17} /></span><h2 className="m-0 text-sm leading-tight font-semibold">{title}</h2></div>
          <p className="mt-2 mb-0 text-[23px] leading-tight font-bold tracking-[-.7px] tabular-nums">{value}</p><p className="mt-1 mb-0 text-sm text-muted">{note}</p>
        </section>)}
      </div>
      <div className="grid gap-5 min-[1100px]:grid-cols-[minmax(0,2.15fr)_minmax(0,1fr)]">
        <SalesGraph week={briefing.sales_last_7_days ?? []} />
        <section className={`${card} flex flex-col`}><CardHeader title="Quick actions" />
          <div className="flex flex-1 flex-col gap-2.5 p-4">
            {actions.map(({ title, note, icon, page }, i) => <button key={title} aria-label={title} onClick={() => onNavigate(page)} className={`flex min-h-[55px] flex-1 items-center gap-3 rounded-lg border px-3 py-1.5 text-left ${i === 0 ? 'border-[#d9e8dc] bg-[#edf5ee] hover:bg-[#e4f0e7]' : 'border-line bg-white hover:bg-canvas'}`}><span className={`grid size-8 shrink-0 place-items-center rounded-lg ${i === 0 ? 'bg-pine text-white' : 'bg-mint text-pine'}`}><Icon name={icon} size={17} /></span><span className="flex-1"><span className="block text-sm font-semibold text-ink">{title}</span><span className="mt-0.5 block text-sm leading-tight text-muted">{note}</span></span><Icon name="chevron" size={16} className="shrink-0 text-muted" /></button>)}
          </div>
        </section>
      </div>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <section className={`${card} overflow-hidden`}><CardHeader title="Low stock alerts" icon="alert" action={link('View inventory', 'Stock')} />
          <div className="overflow-x-auto"><table className="w-full border-collapse text-left text-sm"><thead className="border-b border-line bg-[#f3f6f3] text-muted"><tr>{['Product', 'In stock', 'Reorder at'].map(h => <th key={h} scope="col" className="px-4 py-2.5 font-semibold whitespace-nowrap">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-line">{briefing.low_stock.slice(0, 5).map(item => <tr key={item.id}><th scope="row" className="px-4 py-2.5 font-medium">{item.label}</th><td className="px-4 py-2.5"><Badge tone="amber">{item.total} {item.unit}</Badge></td><td className="px-4 py-2.5 text-muted">{item.reorder_level} {item.unit}</td></tr>)}{!briefing.low_stock.length && <tr><td colSpan={3} className="px-4 py-2.5 text-muted">No items below their reorder level.</td></tr>}</tbody></table></div>
        </section>
        <section className={card}><CardHeader title="Upcoming reminders" icon="calendar" action={link('View all', 'Reminders')} />
          <ul className="m-0 list-none divide-y divide-line p-0">{reminders.slice(0, 4).map(reminder => <li className="flex min-h-[61px] items-center gap-3 px-5 py-2" key={reminder.id}><span className="grid size-8 shrink-0 place-items-center rounded-lg bg-mint text-pine"><Icon name="clock" size={16} /></span><div className="min-w-0 flex-1"><div className="text-sm font-semibold">{reminder.reason}</div><div className="mt-0.5 text-sm text-muted">{parseApiDate(reminder.due_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}</div></div><Badge tone={reminder.is_due ? 'amber' : 'green'}>{reminder.is_due ? 'Due' : 'Upcoming'}</Badge></li>)}{!reminders.length && <li className="p-5 text-sm text-muted">No active reminders.</li>}</ul>
        </section>
        <section className={card}><CardHeader title="Recent business activity" icon="clock" action={link('View transactions', 'Transactions')} />
          <ul className="m-0 list-none divide-y divide-line p-0">{activity.slice(0, showMoreActivity ? activity.length : 3).map((event, index) => <li className="flex min-h-[62px] items-center gap-3 px-5 py-2" key={`${event.type}-${event.created_at}-${index}`}><span className="grid size-8 shrink-0 place-items-center rounded-lg bg-mint text-pine"><Icon name={event.type === 'bill' ? 'receipt' : event.type === 'receive' ? 'truck' : 'layers'} size={16} /></span><div className="min-w-0 flex-1"><div className="text-sm font-semibold">{event.description}</div><div className="mt-0.5 text-sm text-muted">{parseApiDate(event.created_at).toLocaleString('en-IN')}</div></div><div className="text-sm font-semibold whitespace-nowrap">{event.total_inr == null ? '' : money(event.total_inr)}</div></li>)}{!activity.length && <li className="p-5 text-sm text-muted">No recent sales or stock activity.</li>}</ul>
          {activity.length > 3 && <button className={`${textLink} mx-5 border-0 bg-transparent p-0`} onClick={() => setShowMoreActivity(value => !value)}>{showMoreActivity ? 'View less' : `View more (${activity.length - 3})`}</button>}
        </section>
        <section className={card} aria-label="Shop follow-ups">
          <div className="grid grid-cols-3 gap-1 border-b border-line p-2" role="tablist" aria-label="Customer and stock summaries">{(Object.keys(insights) as Insight[]).map(key => <button key={key} role="tab" aria-selected={insight === key} onClick={() => { setInsight(key); setShowMore(false) }} className={`flex min-h-11 flex-col items-center justify-center rounded-md border-0 px-2 py-1 text-xs font-semibold sm:text-sm ${insight === key ? 'bg-mint text-pine' : 'bg-transparent text-muted hover:bg-canvas'}`}><span>{insights[key].label}</span><strong className="text-base">{insights[key].count}</strong></button>)}</div>
          <div role="tabpanel">
            <CardHeader title={insight === 'waiting' ? 'Customer requests' : insights[insight].label} action={insight !== 'stock' ? link('Open requests', 'Requests') : undefined} />
            <ul className="m-0 list-none divide-y divide-line p-0">{visibleRows.map(row => <li className="px-5 py-3" key={row.key}><div className="text-sm font-semibold">{row.title}</div><div className="mt-0.5 text-sm text-muted">{row.detail}</div></li>)}{!busy && !error && rows.length === 0 && <li className="p-5 text-sm text-muted">{insight === 'stock' ? 'No stock actions right now.' : insight === 'waiting' ? 'No customers are waiting for stock.' : 'No callbacks are due.'}</li>}</ul>
            {rows.length > 3 && <button className={`${textLink} mx-5 border-0 bg-transparent p-0`} onClick={() => setShowMore(value => !value)}>{showMore ? 'View less' : `View more (${rows.length - 3})`}</button>}
          </div>
        </section>
        <div className="lg:col-span-2"><SupplierOrders orders={briefing.reorder} /></div>
      </div>
    </>}
  </section>
}

function insightRows(insight: Insight, briefing: Briefing, attention: AttentionItem[]): Row[] {
  if (insight === 'stock') return attention.map(item => ({ key: String(item.id), title: item.label, detail: stockAction(item) }))
  const requests: RequestItem[] = insight === 'waiting' ? briefing.turned_away : briefing.callbacks
  return requests.map(item => ({ key: String(item.id), title: `${item.customer || 'Customer'} · ${item.item}`, detail: `${item.count} requested · ${item.value_inr == null ? 'Value unknown' : money(item.value_inr)}${insight === 'callbacks' && item.customer_phone ? ` · ${item.customer_phone}` : ''}` }))
}

function stockAction(item: AttentionItem) {
  if (item.recommended_action === 'both') return `Restock showcase and reorder · ${item.showcase_restock_qty} + ${item.supplier_reorder_qty}`
  if (item.recommended_action === 'bring_from_godown') return `Move ${item.showcase_restock_qty} from godown`
  if (item.recommended_action === 'reorder_from_supplier') return `Reorder ${item.supplier_reorder_qty} from supplier`
  return 'Review stock'
}
