import { useEffect, useState } from 'react'
import { getCustomers, getInsights, getMonthlyReport, getSalesInsights, getSuppliers, type CustomerProfile, type Insights, type MonthlyReport as MonthlyData, type SalesInsights as SalesData, type SupplierProfile } from '../api'
import { BarList } from '../components/ui'

type View = 'sales' | 'demand' | 'monthly' | 'contacts'
type ContactTab = 'customers' | 'suppliers'

export default function Business() {
  const [view, setView] = useState<View>('sales')
  return <section className="data-screen">
    <div className="screen-heading"><div><span className="eyebrow">SHOP BUSINESS</span><h2>Intelligence &amp; Analytics</h2></div></div>
    <div className="section-tabs" aria-label="Business sections">
      <button aria-pressed={view === 'sales'} onClick={() => setView('sales')}>Sales insights</button>
      <button aria-pressed={view === 'demand'} onClick={() => setView('demand')}>Demand insights</button>
      <button aria-pressed={view === 'monthly'} onClick={() => setView('monthly')}>Monthly report</button>
      <button aria-pressed={view === 'contacts'} onClick={() => setView('contacts')}>Customers &amp; suppliers</button>
    </div>
    {view === 'sales' ? <SalesInsights /> : view === 'demand' ? <DemandInsights /> : view === 'monthly' ? <MonthlyReport /> : <Contacts />}
  </section>
}

function MonthlyReport() {
  const today = new Date()
  const [month, setMonth] = useState(`${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}`)
  const [data, setData] = useState<MonthlyData | null>(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    const [year, period] = month.split('-').map(Number)
    setBusy(true); setError('')
    getMonthlyReport(year, period).then(result => { if (active) setData(result) })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : 'Could not load the monthly report.') })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [month])
  return <section className="contacts-section">
    <div className="screen-heading contacts-heading"><div><h3>Monthly shop report</h3><p className="settings-description">Recorded activity for the selected calendar month.</p></div><label className="field-label">Month<input aria-label="Report month" type="month" value={month} onChange={event => { if (event.target.value) setMonth(event.target.value) }} /></label></div>
    {busy && <p className="status-card">Loading monthly report…</p>}{error && <p className="error-card" role="alert">{error}</p>}
    {data && <>
      <div className="summary-grid"><div className="metric"><span>Posted sales</span><strong>₹{data.posted_sales_inr.toLocaleString('en-IN')}</strong><span>{data.posted_bill_count} completed bills</span></div><div className="metric"><span>Customer requests</span><strong>{data.customer_request_count}</strong><span>{data.fulfilled_request_count} fulfilled follow-ups</span></div><div className="metric"><span>Estimated request value</span><strong>₹{data.estimated_request_value_inr.toLocaleString('en-IN')}</strong><span>{data.request_value_unknown_count} with unknown value</span></div><div className="metric"><span>Stock receipts</span><strong>{data.receipt_count}</strong><span>{data.products_received} products · {data.units_received} units</span></div><div className="metric"><span>Recorded shortages</span><strong>{data.shortage_count}</strong><span>Shortage events</span></div></div>
      <article className="data-card"><strong>Attribution limits</strong><p>{data.request_value_basis}</p><p>Recovered sales from callbacks and reorders completed in time are unavailable because the saved records do not link a request to a sale or record whether a reorder prevented a lost sale.</p></article>
    </>}
  </section>
}

function SalesInsights() {
  const [days, setDays] = useState(7)
  const [data, setData] = useState<SalesData | null>(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setBusy(true); setError('')
    getSalesInsights(days).then(result => { if (active) setData(result) })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : 'Could not load sales insights.') })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [days])

  const max = Math.max(1, ...(data?.sales_by_day.map(row => row.sales_inr) ?? []))
  return <section className="contacts-section">
    <div className="screen-heading contacts-heading"><div><h3>Posted sales</h3><p className="settings-description">Only completed bills recorded in Munshi are included.</p></div><label className="field-label">Period<select aria-label="Sales period" value={days} onChange={event => setDays(Number(event.target.value))}><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option></select></label></div>
    {busy && <p className="status-card">Loading sales insights…</p>}{error && <p className="error-card" role="alert">{error}</p>}
    {data && <>
      <div className="summary-grid"><div className="metric"><span>Completed sales</span><strong>₹{data.total_sales_inr.toLocaleString('en-IN')}</strong><span>Last {data.period_days} days</span></div><div className="metric"><span>Completed bills</span><strong>{data.completed_bill_count}</strong><span>Posted sales only</span></div><div className="metric"><span>Average bill</span><strong>₹{data.average_bill_inr.toLocaleString('en-IN', { maximumFractionDigits: 2 })}</strong><span>Completed bills</span></div></div>
      <article className="data-card"><strong>Sales by day</strong>{data.total_sales_inr === 0 ? <p className="empty-note">No completed sales in this period.</p> : <div className="business-sales-chart" role="img" aria-label={`Posted sales for the last ${days} days`}>{data.sales_by_day.map(row => <div className="business-sales-day" key={row.date} title={`${row.date}: ₹${row.sales_inr.toLocaleString('en-IN')} · ${row.completed_bill_count} bills`}><span style={{ height: `${Math.max(row.sales_inr ? 8 : 2, row.sales_inr / max * 100)}%` }} /><small>{new Date(`${row.date}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}</small></div>)}</div>}</article>
      <article className="data-card"><strong>Best-selling products</strong>{data.best_selling.length ? <BarList label="Best-selling products by units" rows={data.best_selling.map(row => ({ name: row.product_name, value: row.units_sold, display: `${row.units_sold} · ₹${row.sales_inr.toLocaleString('en-IN')}` }))} /> : <p className="empty-note">No product sales recorded in this period.</p>}</article>
      <article className="data-card"><strong>Sales by category</strong>{data.sales_by_category.length ? <BarList label="Sales by category" rows={data.sales_by_category.map(row => ({ name: row.category_name, value: row.sales_inr, display: `₹${row.sales_inr.toLocaleString('en-IN')}` }))} /> : <p className="empty-note">No sales to group by category in this period.</p>}</article>
    </>}
  </section>
}

function DemandInsights() {
  const [data, setData] = useState<Insights | null>(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  async function refresh() {
    setBusy(true)
    setError('')
    try { setData(await getInsights()) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load shop insights.') }
    finally { setBusy(false) }
  }

  useEffect(() => { void refresh() }, [])

  return <section className="contacts-section">
    <div className="screen-heading contacts-heading"><div><h3>Last {data?.days ?? 7} days</h3></div><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div>
    {busy && !data && <p className="status-card">Loading insights…</p>}
    {error && <p className="error-card" role="alert">{error}</p>}
    {data && <>
      <div className="summary-grid">
        <div className="metric"><span>Turned away</span><strong>₹{data.turned_away_value_inr}</strong><span>{data.turned_away_count} request{data.turned_away_count === 1 ? '' : 's'}</span></div>
        <div className="metric"><span>Called back</span><strong>₹{data.called_back_value_inr}</strong><span>{data.called_back_count} customer{data.called_back_count === 1 ? '' : 's'}</span></div>
        <div className="metric"><span>Ran out</span><strong>{data.shortages}</strong><span>item{data.shortages === 1 ? '' : 's'}</span></div>
        <div className="metric"><span>Deliveries</span><strong>{data.deliveries}</strong><span>stock received</span></div>
      </div>
      {data.turned_away_unknown_count > 0 && <p className="empty-note">Value is not known for {data.turned_away_unknown_count} request{data.turned_away_unknown_count === 1 ? '' : 's'}.</p>}
      <article className="data-card"><strong>Turned away vs won back (₹)</strong><BarList label="Turned away versus called back value" rows={[{ name: 'Turned away', value: data.turned_away_value_inr, display: `₹${data.turned_away_value_inr}` }, { name: 'Called back', value: data.called_back_value_inr, display: `₹${data.called_back_value_inr}` }]} /></article>
      <article className="data-card"><strong>Most asked</strong>
        {data.most_asked.length === 0 ? <span>No customer requests yet.</span> : <BarList label="Most asked items" rows={data.most_asked.map(row => ({ name: row.item, value: row.count, display: `× ${row.count}` }))} />}
      </article>
      <p className="settings-description">Demand and follow-up counts come from requests and stock records; sales totals come from posted bills in Sales insights.</p>
    </>}
  </section>
}

function Contacts() {
  const [tab, setTab] = useState<ContactTab>('customers')
  const [customers, setCustomers] = useState<CustomerProfile[]>([])
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([])
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  async function refresh() {
    setBusy(true)
    setError('')
    try {
      const [customerRows, supplierRows] = await Promise.all([getCustomers(), getSuppliers()])
      setCustomers(customerRows)
      setSuppliers(supplierRows)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not load contact details.')
    } finally { setBusy(false) }
  }

  useEffect(() => { void refresh() }, [])
  const rows = tab === 'customers' ? customers : suppliers

  return <section className="contacts-section">
    <div className="screen-heading contacts-heading"><div><h3>Contact details</h3></div><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div>
    <div className="section-tabs contact-tabs" aria-label="Contact type">
      <button aria-pressed={tab === 'customers'} onClick={() => setTab('customers')}>Customers</button>
      <button aria-pressed={tab === 'suppliers'} onClick={() => setTab('suppliers')}>Suppliers</button>
    </div>
    {busy && <p className="status-card">Loading contacts…</p>}
    {error && <p className="error-card" role="alert">{error}</p>}
    {!busy && !error && rows.length === 0 && <p className="empty-card">No {tab} found.</p>}
    {!busy && !error && tab === 'customers' && customers.map(customer => <article className="data-card contact-card" key={customer.id}>
      <div className="card-top"><strong>{customer.name}</strong>{customer.phone && <a href={`tel:+${customer.phone.replace(/^\+/, '')}`}>Call</a>}</div>
      <p>{customer.phone ? `Phone: +${customer.phone.replace(/^\+/, '')}` : 'No consented phone number recorded'}</p>
      {customer.requests.length === 0 ? <span>No recorded requests</span> : <div className="contact-history"><strong>{customer.requests.length} recorded request{customer.requests.length === 1 ? '' : 's'}</strong>
        {customer.requests.map(request => <p key={request.id}>{request.item}{request.size ? ` · ${request.size}` : ''} · {request.count} · {request.status}</p>)}
      </div>}
    </article>)}
    {!busy && !error && tab === 'suppliers' && suppliers.map(supplier => <article className="data-card contact-card" key={supplier.id}>
      <div className="card-top"><strong>{supplier.name}</strong><span>{supplier.items.length} items</span></div>
      <p>{supplier.whatsapp ? `WhatsApp: +${supplier.whatsapp.replace(/^\+/, '')}` : 'No WhatsApp number recorded'}</p>
      <div className="contact-history">{supplier.items.map(item => <p key={item.id}>{item.label} · {item.total} {item.unit}{item.low ? ' · Low stock' : ''}</p>)}</div>
    </article>)}
  </section>
}
