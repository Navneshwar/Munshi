import { useEffect, useState, type FormEvent } from 'react'
import { addSupplierQuote, createCustomer, createSupplier, createSupplierProductMapping, deleteCustomer, deleteSupplier, getCustomers, getItems, getSupplierProductMappings, getSupplierQuotes, getSuppliers, updateCustomer, updateSupplier, type CustomerProfile, type RecordId, type StockItem, type SupplierProfile, type SupplierProductMapping, type SupplierQuote } from '../api'
import Pagination from '../components/Pagination'
import { useDialogs } from '../components/DialogProvider'
import { money } from '../components/ui'

type Kind = 'customers' | 'suppliers'
export default function People({ initialKind = 'customers', onKindChange, onOpenCredit }: { initialKind?: Kind; onKindChange?: (kind: Kind) => void; onOpenCredit?: (kind: 'customer' | 'supplier', id: RecordId) => void }) {
  const { confirm, notify } = useDialogs()
  const [kind, setKind] = useState<Kind>(initialKind)
  const [customers, setCustomers] = useState<CustomerProfile[]>([])
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([])
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState<{ id: RecordId; name: string; contact: string } | null>(null)
  const [adding, setAdding] = useState(false)
  const [name, setName] = useState('')
  const [contact, setContact] = useState('')
  const [consent, setConsent] = useState(false)
  const [mappingSupplier, setMappingSupplier] = useState<SupplierProfile | null>(null)
  const term = query.trim().toLowerCase()
  const matches = (row: CustomerProfile | SupplierProfile) => !term || `${row.name} ${'phone' in row ? row.phone ?? '' : row.whatsapp ?? ''}`.toLowerCase().includes(term)
  const shownCustomers = customers.filter(matches)
  const shownSuppliers = suppliers.filter(matches)
  const rows = kind === 'customers' ? shownCustomers : shownSuppliers
  const pageSize = 10
  const currentPage = Math.min(page, Math.max(1, Math.ceil(rows.length / pageSize)))
  const visibleCustomers = shownCustomers.slice((currentPage - 1) * pageSize, currentPage * pageSize)
  const visibleSuppliers = shownSuppliers.slice((currentPage - 1) * pageSize, currentPage * pageSize)
  // Long histories stay readable: first two entries, then a count.
  const brief = (parts: string[]) => parts.length ? parts.slice(0, 2).join(' | ') + (parts.length > 2 ? ` | +${parts.length - 2} more` : '') : ''

  async function refresh() {
    setBusy(true); setError('')
    try {
      if (kind === 'customers') setCustomers(await getCustomers())
      else setSuppliers(await getSuppliers())
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load people.') }
    finally { setBusy(false) }
  }
  useEffect(() => { void refresh() }, [kind])

  async function save(event: FormEvent) {
    event.preventDefault(); setError('')
    if (!name.trim()) { setError('Enter a name.'); return }
    setBusy(true)
    try {
      if (editing) {
        if (kind === 'customers') await updateCustomer(editing.id, { name: name.trim(), phone: contact.trim() || null, phone_consent: consent })
        else await updateSupplier(editing.id, { name: name.trim(), whatsapp: contact.trim() })
      } else if (kind === 'customers') await createCustomer({ name: name.trim(), phone: contact.trim() || null, phone_consent: consent })
      else await createSupplier({ name: name.trim(), whatsapp: contact.trim() })
      setAdding(false); setEditing(null); setName(''); setContact(''); await refresh()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not save this contact.') }
    finally { setBusy(false) }
  }

  function edit(row: CustomerProfile | SupplierProfile) {
    setEditing({ id: row.id, name: row.name, contact: kind === 'customers' ? (row as CustomerProfile).phone ?? '' : (row as SupplierProfile).whatsapp ?? '' })
    setName(row.name); setContact(kind === 'customers' ? (row as CustomerProfile).phone ?? '' : (row as SupplierProfile).whatsapp ?? '')
    setConsent(kind === 'customers' && !!(row as CustomerProfile).phone_consent_at)
  }

  async function remove(row: CustomerProfile | SupplierProfile) {
    const name = kind === 'customers' ? 'customer' : 'supplier'
    const impact = kind === 'customers'
      ? 'Their requests and bills will remain, but will no longer show this customer.'
      : 'Their products and stock will remain, but will no longer be linked to this supplier.'
    const approved = await confirm({ title: `Deactivate ${row.name}?`, message: impact, confirmLabel: 'Deactivate', destructive: true })
    if (!approved) return
    setBusy(true); setError('')
    try {
      if (kind === 'customers') {
        await deleteCustomer(row.id)
        setCustomers(current => current.filter(contact => contact.id !== row.id))
      } else {
        await deleteSupplier(row.id)
        setSuppliers(current => current.filter(contact => contact.id !== row.id))
      }
      notify(`${row.name} deactivated.`)
    } catch (reason) { const message = reason instanceof Error ? reason.message : `Could not deactivate this ${name}.`; setError(message); notify(message, 'error') }
    finally { setBusy(false) }
  }

  return <section className="data-screen"><div className="screen-heading"><h2>{kind === 'customers' ? 'Customers' : 'Suppliers'}</h2>{!adding && !editing && <button className="primary-action" onClick={() => { setAdding(true); setName(''); setContact(''); setConsent(false) }}>＋ Add {kind === 'customers' ? 'customer' : 'supplier'}</button>}</div>
    <div className="section-tabs" aria-label="People type"><button aria-pressed={kind === 'customers'} onClick={() => { setKind('customers'); onKindChange?.('customers'); setQuery(''); setPage(1); setAdding(false); setEditing(null) }}>Customers</button><button aria-pressed={kind === 'suppliers'} onClick={() => { setKind('suppliers'); onKindChange?.('suppliers'); setQuery(''); setPage(1); setAdding(false); setEditing(null) }}>Suppliers</button></div>
    <form className="stock-search" onSubmit={event => event.preventDefault()}><input type="search" value={query} onChange={event => { setQuery(event.target.value); setPage(1) }} placeholder={`Search ${kind}`} aria-label={`Search ${kind}`} /></form>
    {(adding || editing) && <form className="receive-form contact-form" onSubmit={event => void save(event)}><h3>{editing ? 'Edit' : 'Add'} {kind === 'customers' ? 'customer' : 'supplier'}</h3><label>Name<input required autoFocus value={name} onChange={event => setName(event.target.value)} /></label><label>{kind === 'customers' ? 'Phone' : 'WhatsApp'}<input value={contact} onChange={event => setContact(event.target.value)} /></label>{kind === 'customers' && <label className="check-row"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} />Customer agreed to be called or messaged on this number</label>}<div className="row-actions"><button className="primary-action" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button><button type="button" className="refresh" onClick={() => { setAdding(false); setEditing(null); setError('') }}>Cancel</button></div></form>}
    {error && <p className="error-card" role="alert">{error}</p>}{busy && rows.length === 0 && <p className="status-card">Loading {kind}…</p>}{!busy && !error && rows.length === 0 && <p className="empty-card">No {kind} found.</p>}
    <div className="people-directory-table">
      {kind === 'customers' ? <div className="directory-table-wrap"><table className="directory-table"><thead><tr><th>Customer</th><th>Contact</th><th>Request history</th><th>Actions</th></tr></thead><tbody>{visibleCustomers.map(row => <tr key={row.id}><th scope="row">{row.name}</th><td>{row.phone ? <>{`+${row.phone.replace(/^\+/, '')}`}<br /><small>{row.phone_consent_at ? 'Agreed to contact' : 'No consent recorded'}</small></> : '—'}</td><td>{brief(row.requests.map(request => `${request.item}${request.size ? ` · ${request.size}` : ''} · ${request.count == null ? 'Quantity unknown' : request.count} · ${request.status}`)) || 'No recorded requests'}</td><td><div className="directory-actions"><button className="small-action" disabled={busy} onClick={() => onOpenCredit?.('customer', row.id)}>Credit statement</button><button className="small-action" disabled={busy} onClick={() => edit(row)}>Edit</button><button className="small-action contact-delete" disabled={busy} aria-label={`Deactivate ${row.name}`} onClick={() => void remove(row)}>Deactivate</button></div></td></tr>)}</tbody></table></div>
        : <div className="directory-table-wrap"><table className="directory-table"><thead><tr><th>Supplier</th><th>WhatsApp</th><th>Linked items</th><th>Actions</th></tr></thead><tbody>{visibleSuppliers.map(row => <tr key={row.id}><th scope="row">{row.name}</th><td>{row.whatsapp ? `+${row.whatsapp.replace(/^\+/, '')}` : '—'}</td><td>{brief(row.items.map(item => `${item.label} · ${item.total} ${item.unit}`)) || 'No linked products'}</td><td><div className="directory-actions"><button className="small-action" disabled={busy} onClick={() => onOpenCredit?.('supplier', row.id)}>Payables</button><button className="small-action" disabled={busy} onClick={() => setMappingSupplier(row)}>{mappingSupplier?.id === row.id ? 'Hide products' : 'Products & quotes'}</button><button className="small-action" disabled={busy} onClick={() => edit(row)}>Edit</button><button className="small-action contact-delete" disabled={busy} aria-label={`Deactivate ${row.name}`} onClick={() => void remove(row)}>Deactivate</button></div></td></tr>)}</tbody></table></div>}
    </div>
    {kind === 'suppliers' && mappingSupplier && <SupplierProductPanel supplier={mappingSupplier} onClose={() => setMappingSupplier(null)} />}
    <Pagination total={rows.length} page={currentPage} pageSize={pageSize} onPageChange={setPage} />
  </section>
}

function SupplierProductPanel({ supplier, onClose }: { supplier: SupplierProfile; onClose: () => void }) {
  const [products, setProducts] = useState<StockItem[]>([])
  const [mappings, setMappings] = useState<SupplierProductMapping[]>([])
  const [quotes, setQuotes] = useState<Record<string, SupplierQuote[]>>({})
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function refresh() {
    setBusy(true); setError('')
    try { const [items, rows] = await Promise.all([getItems(), getSupplierProductMappings(supplier.id)]); setProducts(items); setMappings(rows) }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load supplier products.') }
    finally { setBusy(false) }
  }
  useEffect(() => { void refresh() }, [supplier.id])
  async function addMapping(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const form = new FormData(formElement)
    const product = products.find(row => String(row.id) === String(form.get('product')))
    if (!product) { setError('Choose a product.'); return }
    setBusy(true); setError('')
    try {
      const price = String(form.get('price') || '')
      await createSupplierProductMapping(supplier.id, { product_id: product.id, supplier_product_name: String(form.get('name') || '') || undefined, supplier_product_code: String(form.get('code') || '') || undefined, quoted_price: price ? Number(price) : null, moq: String(form.get('moq') || '') ? Number(form.get('moq')) : null, lead_time_days: String(form.get('lead') || '') ? Number(form.get('lead')) : null })
      formElement.reset(); await refresh()
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not link this product.') }
    finally { setBusy(false) }
  }
  async function addQuote(event: FormEvent<HTMLFormElement>, mapping: SupplierProductMapping) {
    event.preventDefault(); const formElement = event.currentTarget; const form = new FormData(formElement); const product = products.find(row => String(row.id) === String(mapping.product_id))
    if (!product) return
    setBusy(true); setError('')
    try { await addSupplierQuote(mapping.id, { price: Number(form.get('price')), unit: product.unit, source_type: 'manual' }); formElement.reset(); await refresh(); setQuotes(current => ({ ...current, [String(mapping.id)]: [] })) }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not add supplier quote.') }
    finally { setBusy(false) }
  }
  async function showQuotes(id: RecordId) {
    if (quotes[String(id)]) { setQuotes(current => { const next = { ...current }; delete next[String(id)]; return next }); return }
    try { const rows = await getSupplierQuotes(id); setQuotes(current => ({ ...current, [String(id)]: rows })) }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load quote history.') }
  }
  return <article className="data-card"><div className="card-top"><div><strong>{supplier.name} · supplier products and quotes</strong></div><button className="refresh" onClick={onClose}>Close</button></div>
    {error && <p className="error-card" role="alert">{error}</p>}
    <form className="receive-form" onSubmit={event => void addMapping(event)}><label>Shop product<select name="product" required defaultValue=""><option value="">Choose product</option>{products.map(product => <option key={product.id} value={product.id}>{product.label}{product.brand ? ` · ${product.brand}` : ''}</option>)}</select></label><label>Supplier product name<input name="name"/></label><label>Supplier code<input name="code"/></label><label>Current quote (₹)<input name="price" type="number" min="0" step="0.01"/></label><label>Minimum order quantity<input name="moq" type="number" min="1" step="1"/></label><label>Lead time (days)<input name="lead" type="number" min="0" step="1"/></label><button className="primary-action" disabled={busy}>Link product</button></form>
    {mappings.map(mapping => <section className="data-card" key={mapping.id}><div className="card-top"><strong>{products.find(row => String(row.id) === String(mapping.product_id))?.label || `Product ${mapping.product_id}`}</strong><span>Quote {mapping.quoted_price == null ? '—' : money(Number(mapping.quoted_price))} · MOQ {mapping.moq ?? '—'} · Lead {mapping.lead_time_days ?? '—'} days</span></div><p>{mapping.supplier_product_name || 'Supplier name not set'}{mapping.supplier_product_code ? ` · ${mapping.supplier_product_code}` : ''}</p><form className="row-actions" onSubmit={event => void addQuote(event, mapping)}><label>New quote (₹)<input name="price" type="number" min="0" step="0.01" required/></label><button className="small-action" disabled={busy}>Record quote</button><button type="button" className="small-action" onClick={() => void showQuotes(mapping.id)}>Quote history</button></form>{quotes[String(mapping.id)]?.map(quote => <p key={quote.id}>{new Date(quote.observed_at).toLocaleDateString('en-IN')} · {money(Number(quote.price))} / {quote.unit} · {quote.source_type}</p>)}</section>)}
    {!busy && mappings.length === 0 && <p className="empty-card">No products linked to this supplier yet.</p>}
  </article>
}
