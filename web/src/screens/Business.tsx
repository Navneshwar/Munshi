import { useEffect, useState } from 'react'
import { getCustomers, getSuppliers, type CustomerProfile, type SupplierProfile } from '../api'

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
  return <article className="empty-card sales-empty">
    <h3>Sales data isn’t available yet</h3>
    <p>Munshi has no completed-sale records or connected sales source. It won’t treat stock movements or customer requests as sales.</p>
  </article>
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
      <div className="card-top"><strong>{customer.name}</strong>{customer.phone && <a href={`tel:${customer.phone}`}>Call</a>}</div>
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
