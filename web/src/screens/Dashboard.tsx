import { useEffect, useState } from 'react'
import { getBriefing, getFinanceSummary, getPurchases, getReminders, getSalesInsights, getSettings, parseApiDate, type Briefing, type FinanceSummary, type Reminder, type RequestItem, type PurchaseBill } from '../api'
import { Badge, CardHeader, Icon, InfoTip, Modal, button, card, money, primary, screen, textLink } from '../components/ui'
import { markTourDone, tourDone } from '../components/Tutorial'
import { LineChart } from '../components/charts'
import Balance from '../components/BalanceTiles'
import { Tally } from '../components/motion'

type Page = 'Billing' | 'Stock' | 'Requests' | 'Customers' | 'Business' | 'Transactions' | 'Reminders' | 'Purchases' | 'Catalogue' | 'Finance'
type Insight = 'stock' | 'waiting' | 'callbacks'
type Row = { key: string; title: string; detail: string }
type Day = { date: string; sales_inr: number }

const dateKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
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
  useEffect(() => {
    if (period !== 'Monthly' || month) return
    getSalesInsights(30).then(data => setMonth(lastDays(30, data.sales_by_day))).catch(reason => setMonthError(reason instanceof Error ? reason.message : 'Monthly sales are unavailable.'))
  }, [period, month])
  const days = period === 'Weekly' ? lastDays(7, week) : month
  const total = days?.reduce((sum, day) => sum + day.sales_inr, 0) ?? 0
  return <section className={`${card} px-5 pt-5 pb-4 sm:px-6`}>
    <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
      <div><h2 className="m-0 text-[17px] font-bold tracking-[-.3px]">Sales overview</h2><p className="mt-1 mb-0 text-sm text-muted">Completed sales for the {period === 'Weekly' ? 'last 7 days' : 'last 30 days'}</p></div>
      <div role="group" aria-label="Sales period" className="inline-flex gap-0.5 rounded-[9px] border border-line bg-[#f3f6f3] p-0.5">{(['Weekly', 'Monthly'] as const).map(option => <button key={option} type="button" aria-pressed={period === option} onClick={() => setPeriod(option)} className={`min-h-11 rounded-[7px] border-0 px-3.5 text-sm font-semibold ${option === period ? 'bg-white text-pine shadow-[0_1px_3px_#23442d26]' : 'bg-transparent text-muted hover:bg-mint'}`}>{option}</button>)}</div>
    </div>
    {!days ? <p className="mt-5 text-sm text-muted">{monthError || 'Loading monthly sales…'}</p> : <>
      <div className="mt-5"><div className="text-sm font-medium text-muted">{period === 'Weekly' ? 'Last 7 days total' : 'Last 30 days total'}</div><div className="mt-0.5 text-[30px] leading-tight font-bold tracking-[-1.1px] tabular-nums" aria-live="polite"><Tally value={total} format={money} /></div></div>
      {total === 0 ? <p className="mt-2 mb-0 text-sm text-muted">No completed sales in this period yet.</p> : <LineChart key={period} reveal title="Completed sales in rupees" unit={{ kind: 'inr' }} points={days.map(day => ({ date: day.date, value: day.sales_inr }))} />}
    </>}
  </section>
}

export default function Dashboard({ onNavigate, onOpenBalance, onStartTour }: { onNavigate: (page: Page) => void; onOpenBalance?: (kind: 'customer' | 'supplier') => void; onStartTour?: () => void }) {
  const [showTourBanner, setShowTourBanner] = useState(() => !!onStartTour && !tourDone())
  const [briefing, setBriefing] = useState<Briefing | null>(null)
  const [reminders, setReminders] = useState<Reminder[]>([])
  const [purchasesToday, setPurchasesToday] = useState<number | null>(null)
  const [upcomingShipments, setUpcomingShipments] = useState<PurchaseBill[]>([])
  const [finance, setFinance] = useState<FinanceSummary | null>(null)
  const [shopName, setShopName] = useState('')
  const [ownerWhatsapp, setOwnerWhatsapp] = useState('')
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [insight, setInsight] = useState<Insight>('stock')
  const [details, setDetails] = useState<Insight | null>(null)
  const [showMore, setShowMore] = useState(false)
  const [showMoreActivity, setShowMoreActivity] = useState(false)

  async function refresh() {
    setBusy(true); setError('')
    try {
      const summary = await getBriefing()
      setBriefing(summary)
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load the dashboard.') }
    finally { setBusy(false) }
    // Secondary cards: a failure here only marks that card unavailable.
    getReminders('active').then(setReminders).catch(() => setReminders([]))
    getFinanceSummary().then(setFinance).catch(() => setFinance(null))
    getPurchases().then(bills => { setPurchasesToday(bills.filter(bill => bill.status === 'posted' && bill.bill_date === dateKey(new Date())).reduce((sum, bill) => sum + bill.grand_total, 0)); setUpcomingShipments(bills.filter(bill => bill.status === 'posted' && bill.due_date && bill.lines.some(line => Number(line.received_quantity) < Number(line.quantity))).sort((a, b) => String(a.due_date).localeCompare(String(b.due_date))).slice(0, 4)) }).catch(() => { setPurchasesToday(null); setUpcomingShipments([]) })
  }
  useEffect(() => { void refresh() }, [])
  useEffect(() => { void getSettings().then(settings => { setShopName(settings.shop_name); setOwnerWhatsapp((settings.owner_whatsapp ?? '').replace(/\D/g, '')) }).catch(() => setShopName('')) }, [])

  const insights: Record<Insight, { label: string; count: number }> = {
    stock: { label: 'Low stock', count: briefing?.low_stock.length ?? 0 },
    waiting: { label: 'Waiting customers', count: briefing?.turned_away.length ?? 0 },
    callbacks: { label: 'Callbacks', count: briefing?.callbacks.length ?? 0 },
  }
  const rows = briefing ? insightRows(insight, briefing) : []
  const visibleRows = showMore ? rows : rows.slice(0, 3)
  const activity = briefing?.recent_activity ?? []
  const turnedAwayValue = briefing ? `${money(briefing.turned_away_value_inr)} turned away${briefing.turned_away_unknown_count ? ` · ${briefing.turned_away_unknown_count} unpriced` : ''}` : ''
  const metrics: [string, React.ReactNode, string, string][] = briefing ? [
    ['Today’s sales', briefing.sales_today_inr == null ? 'Unavailable' : <Tally value={briefing.sales_today_inr} format={money} />, briefing.sales_yesterday_inr == null ? 'Completed bills' : `Yesterday ${money(briefing.sales_yesterday_inr)}${briefing.sales_change_percent == null ? '' : ` · ${briefing.sales_change_percent > 0 ? '+' : ''}${briefing.sales_change_percent}%`}`, 'trend'],
    ['Today’s purchases', purchasesToday == null ? 'Unavailable' : <Tally value={purchasesToday} format={money} />, 'Posted purchase bills', 'bag'],
    ['Waiting customers', String(briefing.turned_away.length), turnedAwayValue, 'users'],
    ['Callbacks ready', String(briefing.callbacks.length), 'Stock has arrived', 'bell'],
    ['Low stock products', String(briefing.low_stock.length), 'Products at or below reorder level', 'layers'],
  ] : []
  if (finance) metrics.push(['Business capital', finance.opening_set ? money(finance.capital_balance) : 'Setup needed', finance.opening_set ? 'Current running balance' : 'Enter the cash you started with', 'wallet'])
  const actions = [
    { title: 'New sale', note: 'Create a bill for the counter', icon: 'plus', page: 'Billing' as const },
    { title: 'Receive purchase', note: 'Record a supplier bill', icon: 'truck', page: 'Purchases' as const },
    { title: 'Add product', note: 'Create a catalogue item', icon: 'box', page: 'Catalogue' as const },
    { title: 'Add customer', note: 'Create a customer account', icon: 'users', page: 'Customers' as const },
  ]
  const link = (name: string, page: Page) => <button className={`${textLink} border-0 bg-transparent p-0`} onClick={() => onNavigate(page)}>{name}<Icon name="chevron" size={15} /></button>
  function openMetric(title: string) {
    if (title === 'Waiting customers') setDetails('waiting')
    else if (title === 'Callbacks ready') setDetails('callbacks')
    else if (title === 'Low stock products') setDetails('stock')
    else onNavigate(title === 'Business capital' ? 'Finance' : title === 'Today’s purchases' ? 'Purchases' : 'Billing')
  }

  return <section className={screen}>
    <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
      <div><h1 className="m-0 text-[30px] leading-tight font-bold tracking-[-1.05px] sm:text-[34px]">{greeting()}</h1><p className="mt-1.5 mb-0 text-sm text-muted sm:text-[15px]">Today at {shopName || 'your shop'}: sales, waiting customers and what to reorder.</p></div>
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="flex min-h-11 items-center gap-2.5 rounded-lg border border-line bg-white px-3.5 text-sm font-semibold text-muted"><Icon name="calendar" size={17} className="text-pine" />{new Date().toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })}</div>
        {briefing && ownerWhatsapp && <a className="inline-flex min-h-11 items-center rounded-lg border border-line bg-white px-4 text-sm font-semibold text-pine no-underline hover:bg-canvas" href={`https://wa.me/${ownerWhatsapp}?text=${encodeURIComponent(briefingText(briefing, shopName))}`} target="_blank" rel="noreferrer">Send briefing to my WhatsApp</a>}
        <button className="inline-flex min-h-11 items-center rounded-lg border border-line bg-white px-4 text-sm font-semibold text-pine hover:bg-canvas disabled:opacity-50" onClick={() => onNavigate('Business')}>Business report</button>
        <button className="inline-flex min-h-11 items-center rounded-lg border border-line bg-white px-4 text-sm font-semibold text-pine hover:bg-canvas disabled:opacity-50" disabled={busy} onClick={() => void refresh()}>{busy && <span className="refresh-spinner" aria-hidden="true" />}Refresh</button>
      </div>
    </div>
    {showTourBanner && <div className="tour-banner" role="note"><span><strong>New to Munshi?</strong> Take the one-minute tour.</span><span className="flex gap-2"><button className={primary} onClick={() => { setShowTourBanner(false); onStartTour?.() }}>Start the tour</button><button className={button} onClick={() => { markTourDone(); setShowTourBanner(false) }}>Not now</button></span></div>}
    {busy && !briefing && <p className={`${card} p-5 text-sm text-muted`}>Loading your shop overview…</p>}
    {error && <div className="mb-5 rounded-lg bg-[#fbf0df] p-3 text-sm font-medium text-[#724616]" role="alert">{error} <button className={`${textLink} border-0 bg-transparent p-0`} onClick={() => void refresh()}>Try again</button></div>}
    {finance && !finance.opening_set && <button type="button" className="mb-5 flex w-full flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-mint px-4 py-3 text-left hover:bg-mint" onClick={() => onNavigate('Finance')}><span><strong className="block">Set up your business capital</strong><small className="text-muted">Enter the cash the business started with, so Munshi can track money in, money out and profit.</small></span><span className="font-semibold text-pine">Set up capital</span></button>}
    {briefing && <>
      <Balance onOpen={onOpenBalance} tally collectionReminder ownerWhatsapp={ownerWhatsapp} />
      <div className="mb-5 grid grid-cols-[repeat(auto-fit,minmax(min(100%,180px),1fr))] gap-3.5" aria-label="Shop overview metrics">
        {metrics.map(([title, value, note, icon]) => <section key={title} className={`${card} cursor-pointer px-4 py-3.5 hover:bg-canvas`} onClick={() => openMetric(title)}>
          <div className="flex min-h-9 items-center gap-2.5"><span className="grid size-8 shrink-0 place-items-center rounded-lg bg-mint text-pine"><Icon name={icon} size={17} /></span><h2 className="m-0 text-sm leading-tight font-semibold">{title}</h2>{metricHelp[title] && <span onClick={e => e.stopPropagation()}><InfoTip text={metricHelp[title]} /></span>}</div>
          <button type="button" aria-label={`View ${title.toLowerCase()} details`} className="block w-full border-0 bg-transparent p-0 text-left text-ink" onClick={e => { e.stopPropagation(); openMetric(title) }}><span className="mt-2 block text-[23px] leading-tight font-bold tracking-[-.7px] tabular-nums">{value}</span><span className="mt-1 block text-sm text-muted">{note}</span><span className="mt-2 block text-xs font-semibold text-pine">View details →</span></button>
        </section>)}
      </div>
      {/* Side by side only when this area is wide; Talk docked beside it makes it narrow. */}
      <div className="@container"><div className="grid gap-5 @min-[860px]:grid-cols-[minmax(0,2.15fr)_minmax(0,1fr)]">
        <SalesGraph week={briefing.sales_last_7_days ?? []} />
        <section className={`${card} flex flex-col`}><CardHeader title="Quick actions" />
          <div className="flex flex-1 flex-col gap-2.5 p-4">
            {actions.map(({ title, note, icon, page }, i) => <button key={title} aria-label={title} onClick={() => onNavigate(page)} className={`flex min-h-[55px] shrink-0 grow items-center gap-3 rounded-lg border px-3 py-1.5 text-left transition-transform duration-100 active:scale-[.98] motion-reduce:transition-none ${i === 0 ? 'border-line bg-mint hover:brightness-95' : 'border-line bg-white hover:bg-canvas'}`}><span className={`grid size-8 shrink-0 place-items-center rounded-lg ${i === 0 ? 'bg-pine text-white' : 'bg-mint text-pine'}`}><Icon name={icon} size={17} /></span><span className="flex-1"><span className="block text-sm font-semibold text-ink">{title}</span><span className="mt-0.5 block text-sm leading-tight text-muted">{note}</span></span><Icon name="chevron" size={16} className="shrink-0 text-muted" /></button>)}
          </div>
        </section>
      </div></div>
      <div className="@container mt-5"><div className="grid gap-5 @min-[720px]:grid-cols-2">
        <section className={`${card} overflow-hidden`}><CardHeader title="Low stock alerts" icon="alert" action={link('View inventory', 'Stock')} />
          <div className="overflow-x-auto"><table className="w-full border-collapse text-left text-sm"><thead className="border-b border-line bg-[#f3f6f3] text-muted"><tr>{['Product', 'In stock', 'Reorder at'].map(h => <th key={h} scope="col" className="px-4 py-2.5 font-semibold whitespace-nowrap">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-line">{briefing.low_stock.slice(0, 5).map(item => <tr key={item.id}><th scope="row" className="px-4 py-2.5 font-medium">{item.label}</th><td className="px-4 py-2.5"><Badge tone="amber">{item.total} {item.unit}</Badge></td><td className="px-4 py-2.5 text-muted">{item.reorder_level} {item.unit}</td></tr>)}{!briefing.low_stock.length && <tr><td colSpan={3} className="px-4 py-2.5 text-muted">No items below their reorder level.</td></tr>}</tbody></table></div>
        </section>
        <section className={card}><CardHeader title="Upcoming reminders" icon="calendar" action={link('View all', 'Reminders')} />
          <ul className="m-0 list-none divide-y divide-line p-0">{reminders.slice(0, 4).map(reminder => <li className="flex min-h-[61px] items-center gap-3 px-5 py-2" key={reminder.id}><span className="grid size-8 shrink-0 place-items-center rounded-lg bg-mint text-pine"><Icon name="clock" size={16} /></span><div className="min-w-0 flex-1"><div className="text-sm font-semibold">{reminder.reason}</div><div className="mt-0.5 text-sm text-muted">{parseApiDate(reminder.due_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}</div></div><Badge tone={reminder.is_due ? 'amber' : 'green'}>{reminder.is_due ? 'Due' : 'Upcoming'}</Badge></li>)}{!reminders.length && <li className="p-5 text-sm text-muted">No active reminders.</li>}</ul>
        </section>
        <section className={card}><CardHeader title="Recent business activity" icon="clock" action={link('View transactions', 'Transactions')} />
          <ul className="m-0 list-none divide-y divide-line p-0">{activity.slice(0, showMoreActivity ? activity.length : 3).map((event, index) => <li className={`flex min-h-[62px] items-center gap-3 px-5 py-2${index >= 3 ? ' reveal-row' : ''}`} key={`${event.type}-${event.created_at}-${index}`}><span className="grid size-8 shrink-0 place-items-center rounded-lg bg-mint text-pine"><Icon name={event.type === 'bill' ? 'receipt' : event.type === 'receive' ? 'truck' : 'layers'} size={16} /></span><div className="min-w-0 flex-1"><div className="text-sm font-semibold">{event.description}</div><div className="mt-0.5 text-sm text-muted">{parseApiDate(event.created_at).toLocaleString('en-IN')}</div></div><div className="text-sm font-semibold whitespace-nowrap">{event.total_inr == null ? '' : money(event.total_inr)}</div></li>)}{!activity.length && <li className="p-5 text-sm text-muted">No recent sales or stock activity.</li>}</ul>
          {activity.length > 3 && <button className={`${textLink} mx-5 border-0 bg-transparent p-0`} onClick={() => setShowMoreActivity(value => !value)}>{showMoreActivity ? 'View less' : `View more (${activity.length - 3})`}</button>}
        </section>
        <section className={card} aria-label="Shop follow-ups">
          <div className="grid grid-cols-3 gap-1 border-b border-line p-2" role="tablist" aria-label="Customer and stock summaries">{(Object.keys(insights) as Insight[]).map(key => <button key={key} role="tab" aria-selected={insight === key} onClick={() => { setInsight(key); setShowMore(false) }} className={`flex min-h-11 flex-col items-center justify-center rounded-md border-0 px-2 py-1 text-xs font-semibold sm:text-sm ${insight === key ? 'bg-mint text-pine' : 'bg-transparent text-muted hover:bg-canvas'}`}><span>{insights[key].label}</span><strong className="text-base">{insights[key].count}</strong></button>)}</div>
          <div role="tabpanel">
            <CardHeader title={insight === 'waiting' ? 'Customer requests' : insights[insight].label} action={insight !== 'stock' ? link('Open requests', 'Requests') : undefined} />
            <ul className="m-0 list-none divide-y divide-line p-0">{visibleRows.map((row, index) => <li className={`px-5 py-3${index >= 3 ? ' reveal-row' : ''}`} key={row.key}><div className="text-sm font-semibold">{row.title}</div><div className="mt-0.5 text-sm text-muted">{row.detail}</div></li>)}{!busy && !error && rows.length === 0 && <li className="p-5 text-sm text-muted">{insight === 'stock' ? 'No stock actions right now.' : insight === 'waiting' ? 'No customers are waiting for stock.' : 'No callbacks are due.'}</li>}</ul>
            {rows.length > 3 && <button className={`${textLink} mx-5 border-0 bg-transparent p-0`} onClick={() => setShowMore(value => !value)}>{showMore ? 'View less' : `View more (${rows.length - 3})`}</button>}
          </div>
        </section>
        <section className={`${card} overflow-hidden`}><CardHeader title="Upcoming shipments" icon="truck" action={link('View purchases', 'Purchases')} />
          <ul className="m-0 list-none divide-y divide-line p-0">{upcomingShipments.map(shipment => <li className="flex min-h-[61px] items-center gap-3 px-5 py-2" key={shipment.id}><span className="grid size-8 shrink-0 place-items-center rounded-lg bg-mint text-pine"><Icon name="calendar" size={16} /></span><div className="min-w-0 flex-1"><div className="text-sm font-semibold">{shipment.lines.filter(line => Number(line.received_quantity) < Number(line.quantity)).map(line => `${line.product_name_snapshot || line.description_snapshot} (${Number(line.quantity) - Number(line.received_quantity)} ${line.unit})`).join(', ')}</div><div className="mt-0.5 text-sm text-muted">Due {parseApiDate(`${shipment.due_date}T00:00:00`).toLocaleDateString('en-IN')} · {shipment.bill_number || `Purchase #${shipment.id}`}</div></div><Badge tone="amber">Awaiting</Badge></li>)}{!upcomingShipments.length && <li className="p-5 text-sm text-muted">No upcoming shipments scheduled.</li>}</ul>
        </section>
      </div></div>
    </>}
    {details && briefing && <Modal title={details === 'stock' ? 'Low stock products' : details === 'waiting' ? 'Waiting customers' : 'Callbacks ready'} onClose={() => setDetails(null)}>
      <div className="max-h-[65vh] overflow-y-auto p-5">
        {details === 'stock' ? <>
          {briefing.low_stock.map(item => <article key={item.id} className="mb-3 rounded-lg border border-line p-3"><strong>{item.label}{item.brand ? ` · ${item.brand}` : ''}</strong><p>Showcase: {item.showcase} · Godown: {item.godown} · Total: {item.total} {item.unit}</p><p>Reorder level: {item.reorder_level} {item.unit} · Supplier: {item.supplier ?? 'Not linked'}</p><p>Retail price: {item.price_inr == null ? 'Unknown' : money(item.price_inr)}</p></article>)}
          {!briefing.low_stock.length && <p>No products are below their reorder level.</p>}
        </> : <>
          {(details === 'waiting' ? briefing.turned_away : briefing.callbacks).map(request => <article key={request.id} className="mb-3 rounded-lg border border-line p-3"><strong>{request.customer ?? 'Customer not recorded'}</strong><p>{request.item}{request.size ? ` · ${request.size}` : ''} · Quantity: {request.count ?? 'Not recorded'}</p><p>Value: {request.value_inr == null ? 'Not priced' : money(request.value_inr)} · Status: {request.status}</p><p>Requested: {parseApiDate(request.created_at).toLocaleString('en-IN')}{request.arrived_at ? ` · Stock arrived: ${parseApiDate(request.arrived_at).toLocaleString('en-IN')}` : ''}</p>{request.customer_phone ? <a className={textLink} href={`tel:${request.customer_phone}`}>Call {request.customer_phone}</a> : <p>Phone not recorded</p>}</article>)}
          {!(details === 'waiting' ? briefing.turned_away : briefing.callbacks).length && <p>No matching customer requests.</p>}
        </>}
        <button className={primary} onClick={() => { onNavigate(details === 'stock' ? 'Stock' : 'Requests'); setDetails(null) }}>{details === 'stock' ? 'Manage inventory' : 'Manage customer requests'}</button>
      </div>
    </Modal>}
  </section>
}

function insightRows(insight: Insight, briefing: Briefing): Row[] {
  if (insight === 'stock') return briefing.low_stock.map(item => ({ key: String(item.id), title: item.label, detail: `${item.total} ${item.unit} in stock · reorder level ${item.reorder_level} ${item.unit}` }))
  const requests: RequestItem[] = insight === 'waiting' ? briefing.turned_away : briefing.callbacks
  return requests.map(item => ({ key: String(item.id), title: `${item.customer || 'Customer'} · ${item.item}`, detail: `${item.count} requested · ${item.value_inr == null ? 'Value unknown' : money(item.value_inr)}${insight === 'callbacks' && item.customer_phone ? ` · ${item.customer_phone}` : ''}` }))
}

// The morning briefing as one WhatsApp message to the owner's own number (Settings > Shop profile).
export function briefingText(briefing: Briefing, shopName: string) {
  const lines = [`Munshi briefing: ${shopName || 'my shop'}, ${new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}`]
  if (briefing.sales_today_inr != null) lines.push(`Sales today: ${money(briefing.sales_today_inr)}`)
  lines.push(`Customers turned away: ${briefing.turned_away.length} (${money(briefing.turned_away_value_inr)}${briefing.turned_away_unknown_count ? `, ${briefing.turned_away_unknown_count} unpriced` : ''})`)
  if (briefing.callbacks.length) lines.push(`Call back (stock arrived): ${briefing.callbacks.map(item => `${item.customer ?? 'customer'} - ${item.item}`).join(', ')}`)
  if (briefing.low_stock.length) lines.push(`Low stock: ${briefing.low_stock.slice(0, 10).map(item => `${item.label} (${item.total} ${item.unit})`).join(', ')}`)
  for (const order of briefing.reorder) lines.push(`Order from ${order.supplier}: ${order.lines.map(line => `${line.label} ${line.qty} ${line.unit}`).join(', ')}`)
  return lines.join('\n')
}

// What each Home number means (shown by the small "i").
const metricHelp: Record<string, string> = {
  'Today’s sales': 'Total of bills completed today, compared with yesterday.',
  'Today’s purchases': 'Supplier purchase bills posted today.',
  'Waiting customers': 'Customers turned away (“illa”) who are still waiting. The rupee value counts only items with a price.',
  'Callbacks ready': 'Items customers asked for that are back in stock. Call them back from Follow-ups.',
  'Low stock products': 'Items whose showcase + godown stock is at or below the reorder level.',
  'Business capital': 'Cash the business started with, plus money in, minus money out.',
}
