import { useEffect, useState } from 'react'
import { getCustomers, getInsights, getSuppliers, type CustomerProfile, type Insights, type SupplierProfile } from '../api'

type View = 'sales' | 'contacts'
type ContactTab = 'customers' | 'suppliers'

export default function Business() {
  const [view, setView] = useState<View>('sales')
  return <section className="data-screen">
    <div className="screen-heading"><div><span className="eyebrow">SHOP BUSINESS</span><h2>Business</h2></div></div>
    <div className="section-tabs" aria-label="Business sections">
      <button aria-pressed={view === 'sales'} onClick={() => setView('sales')}>Sales insights</button>
      <button aria-pressed={view === 'contacts'} onClick={() => setView('contacts')}>Customers &amp; suppliers</button>
    </div>
    {view === 'sales' ? <SalesInsights /> : <Contacts />}
  </section>
}

function SalesInsights() {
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
      <article className="data-card"><strong>Most asked</strong>
        {data.most_asked.length === 0 ? <span>No customer requests yet.</span> : data.most_asked.map(row => <span key={row.item}>{row.item} × {row.count}</span>)}
      </article>
      <p className="settings-description">Counted from requests and stock records. Munshi does not record sales or bills.</p>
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
      <div className="card-top"><strong>{customer.name}</strong>{customer.phone && <a href={`tel:+${customer.phone}`}>Call</a>}</div>
      <p>{customer.phone ? `Phone: +${customer.phone}` : 'No consented phone number recorded'}</p>
      {customer.requests.length === 0 ? <span>No recorded requests</span> : <div className="contact-history"><strong>{customer.requests.length} recorded request{customer.requests.length === 1 ? '' : 's'}</strong>
        {customer.requests.map(request => <p key={request.id}>{request.item}{request.size ? ` · ${request.size}` : ''} · {request.count} · {request.status}</p>)}
      </div>}
    </article>)}
    {!busy && !error && tab === 'suppliers' && suppliers.map(supplier => <article className="data-card contact-card" key={supplier.id}>
      <div className="card-top"><strong>{supplier.name}</strong><span>{supplier.items.length} items</span></div>
      <p>WhatsApp: +{supplier.whatsapp}</p>
      <div className="contact-history">{supplier.items.map(item => <p key={item.id}>{item.label} · {item.total} {item.unit}{item.low ? ' · Low stock' : ''}</p>)}</div>
    </article>)}
  </section>
}
