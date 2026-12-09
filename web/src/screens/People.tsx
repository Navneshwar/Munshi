import { useEffect, useState, type FormEvent } from 'react'
import { createCustomer, createSupplier, deleteCustomer, deleteSupplier, getCustomers, getSuppliers, updateCustomer, updateSupplier, type CustomerProfile, type RecordId, type SupplierProfile } from '../api'
import Pagination from '../components/Pagination'

type Kind = 'customers' | 'suppliers'
export default function People({ initialKind = 'customers', onKindChange }: { initialKind?: Kind; onKindChange?: (kind: Kind) => void }) {
  const [kind, setKind] = useState<Kind>(initialKind)
  const [customers, setCustomers] = useState<CustomerProfile[]>([])
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([])
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [editing, setEditing] = useState<{ id: RecordId; name: string; contact: string } | null>(null)
  const [adding, setAdding] = useState(false)
  const [name, setName] = useState('')
  const [contact, setContact] = useState('')
  const rows = kind === 'customers' ? customers : suppliers
  const pageSize = 10
  const currentPage = Math.min(page, Math.max(1, Math.ceil(rows.length / pageSize)))
  const visibleCustomers = customers.slice((currentPage - 1) * pageSize, currentPage * pageSize)
  const visibleSuppliers = suppliers.slice((currentPage - 1) * pageSize, currentPage * pageSize)

  async function refresh(search = query) {
    setBusy(true); setError('')
    try {
      if (kind === 'customers') setCustomers(await getCustomers(search))
      else setSuppliers(await getSuppliers(search))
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
        if (kind === 'customers') await updateCustomer(editing.id, { name: name.trim(), phone: contact.trim() || null })
        else await updateSupplier(editing.id, { name: name.trim(), whatsapp: contact.trim() })
      } else if (kind === 'customers') await createCustomer({ name: name.trim(), phone: contact.trim() || null })
      else await createSupplier({ name: name.trim(), whatsapp: contact.trim() })
      setAdding(false); setEditing(null); setName(''); setContact(''); await refresh()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not save this contact.') }
    finally { setBusy(false) }
  }

  function edit(row: CustomerProfile | SupplierProfile) {
    setEditing({ id: row.id, name: row.name, contact: kind === 'customers' ? (row as CustomerProfile).phone ?? '' : (row as SupplierProfile).whatsapp ?? '' })
    setName(row.name); setContact(kind === 'customers' ? (row as CustomerProfile).phone ?? '' : (row as SupplierProfile).whatsapp ?? '')
  }

  async function remove(row: CustomerProfile | SupplierProfile) {
    const name = kind === 'customers' ? 'customer' : 'supplier'
    const impact = kind === 'customers'
      ? 'Their requests and bills will remain, but will no longer show this customer.'
      : 'Their products and stock will remain, but will no longer be linked to this supplier.'
    if (!window.confirm(`Deactivate ${row.name}? ${impact}`)) return
    setBusy(true); setError(''); setNotice('')
    try {
      if (kind === 'customers') {
        await deleteCustomer(row.id)
        setCustomers(current => current.filter(contact => contact.id !== row.id))
      } else {
        await deleteSupplier(row.id)
        setSuppliers(current => current.filter(contact => contact.id !== row.id))
      }
      setNotice(`${row.name} deactivated. ${impact}`)
    } catch (reason) { setError(reason instanceof Error ? reason.message : `Could not delete this ${name}.`) }
    finally { setBusy(false) }
  }

  return <section className="data-screen"><div className="screen-heading"><div><span className="eyebrow">SHOP DIRECTORY</span><h2>{kind === 'customers' ? 'Customers' : 'Suppliers'}</h2></div><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div>
    <div className="section-tabs" aria-label="People type"><button aria-pressed={kind === 'customers'} onClick={() => { setKind('customers'); onKindChange?.('customers'); setQuery(''); setPage(1); setAdding(false); setEditing(null); setNotice('') }}>Customers</button><button aria-pressed={kind === 'suppliers'} onClick={() => { setKind('suppliers'); onKindChange?.('suppliers'); setQuery(''); setPage(1); setAdding(false); setEditing(null); setNotice('') }}>Suppliers</button></div>
    <form className="stock-search" onSubmit={event => { event.preventDefault(); setPage(1); void refresh() }}><input value={query} onChange={event => setQuery(event.target.value)} placeholder={`Search ${kind}`} aria-label={`Search ${kind}`} /><button disabled={busy}>Search</button></form>
    {(adding || editing) && <form className="receive-form contact-form" onSubmit={event => void save(event)}><h3>{editing ? 'Edit' : 'Add'} {kind === 'customers' ? 'customer' : 'supplier'}</h3><label>Name<input required value={name} onChange={event => setName(event.target.value)} /></label><label>{kind === 'customers' ? 'Phone' : 'WhatsApp'}<input value={contact} onChange={event => setContact(event.target.value)} /></label><div className="row-actions"><button className="primary-action" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button><button type="button" className="refresh" onClick={() => { setAdding(false); setEditing(null); setError('') }}>Cancel</button></div></form>}
    {notice && <p className="success-card" role="status">{notice}</p>}{error && <p className="error-card" role="alert">{error}</p>}{busy && rows.length === 0 && <p className="status-card">Loading {kind}…</p>}{!busy && !error && rows.length === 0 && <p className="empty-card">No {kind} found.</p>}
    <div className="people-list">{kind === 'customers' && visibleCustomers.map(row => <article className="data-card contact-card" key={row.id}><div className="card-top"><strong>{row.name}</strong><div className="row-actions"><button disabled={busy} onClick={() => edit(row)}>Edit</button><button className="contact-delete" disabled={busy} aria-label={`Deactivate ${row.name}`} onClick={() => void remove(row)}>Deactivate</button>{row.phone && <a className="row-action-link" href={`tel:+${row.phone.replace(/^\+/, '')}`}>Call</a>}</div></div><p>{row.phone ? `+${row.phone.replace(/^\+/, '')}` : 'No phone recorded'}</p><div className="contact-history"><strong>Request history</strong>{row.requests.length ? row.requests.map(request => <p key={request.id}>{request.item}{request.size ? ` · ${request.size}` : ''} · {request.count == null ? 'Quantity unknown' : request.count} · {request.status}</p>) : <p>No recorded requests.</p>}</div></article>)}
    {kind === 'suppliers' && visibleSuppliers.map(row => <article className="data-card contact-card" key={row.id}><div className="card-top"><strong>{row.name}</strong><div className="row-actions"><button disabled={busy} onClick={() => edit(row)}>Edit</button><button className="contact-delete" disabled={busy} aria-label={`Deactivate ${row.name}`} onClick={() => void remove(row)}>Deactivate</button>{row.whatsapp && <a className="row-action-link" href={`https://wa.me/${row.whatsapp.replace(/\D/g, '')}`} target="_blank" rel="noreferrer">WhatsApp</a>}</div></div><p>{row.whatsapp ? `+${row.whatsapp.replace(/^\+/, '')}` : 'No WhatsApp number'}</p><div className="contact-history"><strong>Linked items ({row.items.length})</strong>{row.items.map(item => <p key={item.id}>{item.label} · {item.total} {item.unit}</p>)}</div></article>)}</div>
    <Pagination total={rows.length} page={currentPage} pageSize={pageSize} onPageChange={setPage} />
    {!adding && !editing && <button className="people-add" onClick={() => { setAdding(true); setName(''); setContact('') }}>＋ Add {kind === 'customers' ? 'customer' : 'supplier'}</button>}
  </section>
}
