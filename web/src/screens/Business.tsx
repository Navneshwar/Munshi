import { useEffect, useState } from 'react'
import { getCustomers, getInsights, getMonthlyReport, getSalesRange, getSuppliers, getBalances, type Balances, type CustomerProfile, type Insights, type MonthlyReport as MonthlyData, type SalesInsights as SalesData, type SupplierProfile } from '../api'
import { DotList, LineChart, PeriodPicker, defaultPeriod, periodRange, pointLabel } from '../components/charts'
import Pagination from '../components/Pagination'
import { money } from '../components/ui'
import { BalanceTiles } from '../components/BalanceTiles'
import WhatsAppDraft from '../components/WhatsAppDraft'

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
      <div className="summary-grid"><div className="metric"><span>Posted sales</span><strong>{money(Number(data.posted_sales_inr))}</strong><span>{data.posted_bill_count} completed bills</span></div><div className="metric"><span>Customer requests</span><strong>{data.customer_request_count}</strong><span>{data.fulfilled_request_count} fulfilled follow-ups</span></div><div className="metric"><span>Estimated request value</span><strong>{money(Number(data.estimated_request_value_inr))}</strong><span>{data.request_value_unknown_count} with unknown value</span></div><div className="metric"><span>Stock receipts</span><strong>{data.receipt_count}</strong><span>{data.products_received} products · {data.units_received} units</span></div><div className="metric"><span>Recorded shortages</span><strong>{data.shortage_count}</strong><span>Shortage events</span></div></div>
      <article className="data-card"><strong>Attribution limits</strong><p>{data.request_value_basis}</p><p>Recovered sales from callbacks and reorders completed in time are unavailable because the saved records do not link a request to a sale or record whether a reorder prevented a lost sale.</p></article>
    </>}
  </section>
}

function SalesInsights() {
  const [choice, setChoice] = useState(defaultPeriod('Weekly'))
  const [data, setData] = useState<SalesData | null>(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [page, setPage] = useState(1)
  const [start, end] = periodRange(choice.period, choice.reference, choice.year, choice.custom)

  useEffect(() => {
    let active = true
    if (!start || !end || start > end) { setError('Choose a valid start and end date.'); setBusy(false); return }
    setBusy(true); setError('')
    getSalesRange(start, end).then(result => { if (active) { setData(result); setPage(1) } })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : 'Could not load sales insights.') })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [start, end])

  // Best / mid / low thirds of the products that sold; unsold products are low performers.
  const sold = data?.product_performance.filter(row => row.units_sold > 0) ?? []
  const tier = Math.ceil(sold.length / 3)
  const bands = [
    { label: 'Best performing', rows: sold.slice(0, tier) },
    { label: 'Mid performing', rows: sold.slice(tier, tier * 2) },
    { label: 'Low performing', rows: [...sold.slice(tier * 2), ...(data?.product_performance.filter(row => row.units_sold === 0) ?? [])] },
  ]
  const pageSize = 10
  const bills = data?.bills ?? []
  const current = Math.min(page, Math.max(1, Math.ceil(bills.length / pageSize)))
  return <section className="contacts-section">
    <div className="screen-heading contacts-heading"><div><h3>Sales overview</h3><p className="settings-description">Completed bills only{data ? ` · ${pointLabel(data.start, 'day')} – ${pointLabel(data.end, 'day')}` : ''}.</p></div></div>
    <PeriodPicker value={choice} onChange={setChoice} />
    {busy && <p className="status-card">Loading sales insights…</p>}{error && <p className="error-card" role="alert">{error}</p>}
    {data && !error && <>
      <div className="kpi-grid">
        <div className="metric"><span>Completed sales</span><strong>{money(data.total_sales_inr)}</strong><span>{data.period_days} day{data.period_days === 1 ? '' : 's'}</span></div>
        <div className="metric"><span>Completed bills</span><strong>{data.completed_bill_count}</strong><span>bills</span></div>
        <div className="metric"><span>Average bill</span><strong>{money(Math.round(data.average_bill_inr))}</strong><span>per bill</span></div>
        <div className="metric"><span>GST collected</span><strong>{money(data.tax_total_inr)}</strong><span>on these bills</span></div>
        <div className="metric"><span>Cash bills</span><strong>{money(data.cash_sales_inr)}</strong><span>paid at the counter</span></div>
        <div className="metric"><span>Credit bills</span><strong>{money(data.credit_sales_inr)}</strong><span>given on credit</span></div>
      </div>
      <article className="data-card"><strong>Sales over time (₹)</strong>{data.total_sales_inr === 0 ? <p className="empty-note">No completed sales in this period.</p> : <LineChart title="Sales over time in rupees" unit={{ kind: 'inr' }} granularity={data.granularity} points={data.sales_by_day.map(row => ({ date: row.date, value: row.sales_inr }))} />}</article>
      <article className="data-card"><strong>Bills per {data.granularity === 'month' ? 'month' : 'day'} (count)</strong>{data.completed_bill_count === 0 ? <p className="empty-note">No completed bills in this period.</p> : <LineChart title="Completed bills over time" unit={{ kind: 'count', label: 'bills' }} granularity={data.granularity} points={data.sales_by_day.map(row => ({ date: row.date, value: row.completed_bill_count }))} />}</article>
      <article className="data-card"><strong>Best-selling products (units sold)</strong><DotList label="Best-selling products" unit={{ kind: 'count', label: 'pcs' }} rows={data.best_selling.map(row => ({ name: row.product_name, value: row.units_sold, note: money(row.sales_inr) }))} /></article>
      <article className="data-card"><strong>Sales by category (₹)</strong><DotList label="Sales by category" unit={{ kind: 'inr' }} rows={data.sales_by_category.map(row => ({ name: row.category_name, value: row.sales_inr }))} /></article>
      <h3>Stock performance</h3><p className="settings-description">Ranked by product sales before GST in this period.</p>
      <div className="perf-bands">{bands.map(band => <article className="data-card" key={band.label}><strong>{band.label} ({band.rows.length})</strong>{band.rows.length ? <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Product</th><th>Sold</th><th>In stock</th><th>Sales</th></tr></thead><tbody>{band.rows.map(row => <tr key={row.product_id}><td>{row.product_name}</td><td>{row.units_sold} {row.unit}</td><td>{row.stock} {row.unit}</td><td>{money(row.sales_inr)}</td></tr>)}</tbody></table></div> : <p className="empty-note">No products in this band.</p>}</article>)}</div>
      <h3>Completed sales records</h3>
      {bills.length ? <><div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Bill No.</th><th>Date</th><th>Customer</th><th>Type</th><th>Payment</th><th>GST</th><th>Total</th></tr></thead><tbody>{bills.slice((current - 1) * pageSize, current * pageSize).map(bill => <tr key={bill.id}><td>{bill.bill_number}</td><td>{new Date(bill.bill_date).toLocaleDateString('en-IN')}</td><td>{bill.customer ?? 'Walk-in'}</td><td>{bill.bill_type === 'cash' ? 'Cash' : 'Credit'}</td><td>{bill.payment_status}</td><td>{money(bill.tax_total)}</td><td><strong>{money(bill.grand_total)}</strong></td></tr>)}</tbody></table></div><Pagination total={bills.length} page={current} pageSize={pageSize} onPageChange={setPage} /></> : <p className="empty-note">No completed records in this range.</p>}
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
        <div className="metric"><span>Turned away</span><strong>{money(Number(data.turned_away_value_inr))}</strong><span>{data.turned_away_count} request{data.turned_away_count === 1 ? '' : 's'}</span></div>
        <div className="metric"><span>Called back</span><strong>{money(Number(data.called_back_value_inr))}</strong><span>{data.called_back_count} customer{data.called_back_count === 1 ? '' : 's'}</span></div>
        <div className="metric"><span>Ran out</span><strong>{data.shortages}</strong><span>item{data.shortages === 1 ? '' : 's'}</span></div>
        <div className="metric"><span>Deliveries</span><strong>{data.deliveries}</strong><span>stock received</span></div>
      </div>
      {data.turned_away_unknown_count > 0 && <p className="empty-note">Value is not known for {data.turned_away_unknown_count} request{data.turned_away_unknown_count === 1 ? '' : 's'}.</p>}
      <article className="data-card"><strong>Turned away vs won back (₹)</strong><DotList label="Turned away versus called back value" unit={{ kind: 'inr' }} rows={[{ name: 'Turned away', value: data.turned_away_value_inr }, { name: 'Called back', value: data.called_back_value_inr }]} /></article>
      <article className="data-card"><strong>Most asked items (requests)</strong>
        {data.most_asked.length === 0 ? <span>No customer requests yet.</span> : <DotList label="Most asked items" unit={{ kind: 'count', label: 'requests' }} rows={data.most_asked.map(row => ({ name: row.item, value: row.count }))} />}
      </article>
      <p className="settings-description">Demand and follow-up counts come from requests and stock records; sales totals come from posted bills in Sales insights.</p>
    </>}
  </section>
}

function Contacts() {
  const [tab, setTab] = useState<ContactTab>('customers')
  const [customers, setCustomers] = useState<CustomerProfile[]>([])
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([])
  const [balances, setBalances] = useState<Balances | null>(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  async function refresh() {
    setBusy(true)
    setError('')
    try {
      const [customerRows, supplierRows, owed] = await Promise.all([getCustomers(), getSuppliers(), getBalances()])
      setCustomers(customerRows)
      setSuppliers(supplierRows)
      setBalances(owed)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not load contact details.')
    } finally { setBusy(false) }
  }

  useEffect(() => { void refresh() }, [])
  const rows = tab === 'customers' ? customers : suppliers

  return <section className="contacts-section">
    <div className="screen-heading contacts-heading"><div><h3>Contact details</h3></div><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div>
    {balances && <>
      <BalanceTiles balances={balances} />
      <article className="data-card"><strong>Customers who owe the most (₹)</strong><DotList label="Customer receivables" unit={{ kind: 'inr' }} rows={balances.customers.slice(0, 8).map(row => ({ name: row.name, value: row.outstanding, note: `${row.open_bills} bills` }))} /></article>
      <article className="data-card"><strong>Suppliers we owe (₹)</strong><DotList label="Supplier payables" unit={{ kind: 'inr' }} rows={balances.suppliers.map(row => ({ name: row.name, value: row.outstanding, note: `${row.open_bills} bills` }))} /></article>
    </>}
    <div className="section-tabs contact-tabs" aria-label="Contact type">
      <button aria-pressed={tab === 'customers'} onClick={() => setTab('customers')}>Customers</button>
      <button aria-pressed={tab === 'suppliers'} onClick={() => setTab('suppliers')}>Suppliers</button>
    </div>
    {busy && <p className="status-card">Loading contacts…</p>}
    {error && <p className="error-card" role="alert">{error}</p>}
    {!busy && !error && rows.length === 0 && <p className="empty-card">No {tab} found.</p>}
    {!busy && !error && tab === 'customers' && customers.map(customer => <article className="data-card contact-card" key={customer.id}>
      <div className="card-top"><strong>{customer.name}</strong></div>
      <p>{customer.phone ? `Phone: +${customer.phone.replace(/^\+/, '')}` : 'No consented phone number recorded'}</p>
      <WhatsAppDraft phone={customer.phone} message={`Hello ${customer.name}, this is your shop. How can we help you today?`} />
      {customer.requests.length === 0 ? <span>No recorded requests</span> : <div className="contact-history"><strong>{customer.requests.length} recorded request{customer.requests.length === 1 ? '' : 's'}</strong>
        {customer.requests.map(request => <p key={request.id}>{request.item}{request.size ? ` · ${request.size}` : ''} · {request.count} · {request.status}</p>)}
      </div>}
    </article>)}
    {!busy && !error && tab === 'suppliers' && suppliers.map(supplier => <article className="data-card contact-card" key={supplier.id}>
      <div className="card-top"><strong>{supplier.name}</strong><span>{supplier.items.length} items</span></div>
      <p>{supplier.whatsapp ? `WhatsApp: +${supplier.whatsapp.replace(/^\+/, '')}` : 'No WhatsApp number recorded'}</p>
      <WhatsAppDraft phone={supplier.whatsapp} message={`Hello ${supplier.name}, this is your shop. Please let us know how we can help with your products.`} />
      <div className="contact-history">{supplier.items.map(item => <p key={item.id}>{item.label} · {item.total} {item.unit}{item.low ? ' · Low stock' : ''}</p>)}</div>
    </article>)}
  </section>
}
