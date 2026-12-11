import { useEffect, useState, type FormEvent } from 'react'
import { createCustomer, createSupplier, deleteCustomer, deleteSupplier, getCustomers, getSuppliers, updateCustomer, updateSupplier, type CustomerProfile, type RecordId, type SupplierProfile } from '../api'
import DataButtons from '../components/DataButtons'
import Balance from '../components/BalanceTiles'
import Pagination from '../components/Pagination'
import { useDialogs } from '../components/DialogProvider'
import WhatsAppDraft from '../components/WhatsAppDraft'

type Kind = 'customers' | 'suppliers'
export default function People({ initialKind = 'customers', onKindChange }: { initialKind?: Kind; onKindChange?: (kind: Kind) => void }) {
  const { confirm, notify } = useDialogs()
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
    const approved = await confirm({ title: `Deactivate ${row.name}?`, message: impact, confirmLabel: 'Deactivate', destructive: true })
    if (!approved) return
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
      notify(`${row.name} deactivated.`)
    } catch (reason) { const message = reason instanceof Error ? reason.message : `Could not deactivate this ${name}.`; setError(message); notify(message, 'error') }
    finally { setBusy(false) }
  }

  return <section className="data-screen"><div className="screen-heading"><div><span className="eyebrow">SHOP DIRECTORY</span><h2>{kind === 'customers' ? 'Customers' : 'Suppliers'}</h2><p>Manage {kind}, contact details and purchase history.</p></div><div className="row-actions"><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button>{!adding && !editing && <button className="primary-action" onClick={() => { setAdding(true); setName(''); setContact('') }}>＋ Add {kind === 'customers' ? 'customer' : 'supplier'}</button>}</div></div>
    <Balance />
    <DataButtons key={kind} exports={[{ module: kind, label: kind }]} importModule={kind} onImported={() => void refresh()} />
    <div className="section-tabs" aria-label="People type"><button aria-pressed={kind === 'customers'} onClick={() => { setKind('customers'); onKindChange?.('customers'); setQuery(''); setPage(1); setAdding(false); setEditing(null); setNotice('') }}>Customers</button><button aria-pressed={kind === 'suppliers'} onClick={() => { setKind('suppliers'); onKindChange?.('suppliers'); setQuery(''); setPage(1); setAdding(false); setEditing(null); setNotice('') }}>Suppliers</button></div>
    <form className="stock-search" onSubmit={event => { event.preventDefault(); setPage(1); void refresh() }}><input value={query} onChange={event => setQuery(event.target.value)} placeholder={`Search ${kind}`} aria-label={`Search ${kind}`} /><button disabled={busy}>Search</button></form>
    {(adding || editing) && <form className="receive-form contact-form" onSubmit={event => void save(event)}><h3>{editing ? 'Edit' : 'Add'} {kind === 'customers' ? 'customer' : 'supplier'}</h3><label>Name<input required value={name} onChange={event => setName(event.target.value)} /></label><label>{kind === 'customers' ? 'Phone' : 'WhatsApp'}<input value={contact} onChange={event => setContact(event.target.value)} /></label><div className="row-actions"><button className="primary-action" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button><button type="button" className="refresh" onClick={() => { setAdding(false); setEditing(null); setError('') }}>Cancel</button></div></form>}
    {notice && <p className="success-card" role="status">{notice}</p>}{error && <p className="error-card" role="alert">{error}</p>}{busy && rows.length === 0 && <p className="status-card">Loading {kind}…</p>}{!busy && !error && rows.length === 0 && <p className="empty-card">No {kind} found.</p>}
    <div className="people-directory-table">
      {kind === 'customers' ? <div className="directory-table-wrap"><table className="directory-table"><thead><tr><th>Customer</th><th>Contact</th><th>Request history</th><th>Actions</th></tr></thead><tbody>{visibleCustomers.map(row => <tr key={row.id}><th scope="row">{row.name}</th><td>{row.phone ? `+${row.phone.replace(/^\+/, '')}` : '—'}</td><td>{row.requests.length ? row.requests.map(request => `${request.item}${request.size ? ` · ${request.size}` : ''} · ${request.count == null ? 'Quantity unknown' : request.count} · ${request.status}`).join(' | ') : 'No recorded requests'}</td><td><div className="directory-actions"><button className="small-action" disabled={busy} onClick={() => edit(row)}>Edit</button><button className="small-action contact-delete" disabled={busy} aria-label={`Deactivate ${row.name}`} onClick={() => void remove(row)}>Deactivate</button><WhatsAppDraft phone={row.phone} message={`Hello ${row.name}, this is your shop. How can we help you today?`} /></div></td></tr>)}</tbody></table></div>
        : <div className="directory-table-wrap"><table className="directory-table"><thead><tr><th>Supplier</th><th>WhatsApp</th><th>Linked items</th><th>Actions</th></tr></thead><tbody>{visibleSuppliers.map(row => <tr key={row.id}><th scope="row">{row.name}</th><td>{row.whatsapp ? `+${row.whatsapp.replace(/^\+/, '')}` : '—'}</td><td>{row.items.length ? row.items.map(item => `${item.label} · ${item.total} ${item.unit}`).join(' | ') : 'No linked products'}</td><td><div className="directory-actions"><button className="small-action" disabled={busy} onClick={() => edit(row)}>Edit</button><button className="small-action contact-delete" disabled={busy} aria-label={`Deactivate ${row.name}`} onClick={() => void remove(row)}>Deactivate</button><WhatsAppDraft phone={row.whatsapp} message={`Hello ${row.name}, this is your shop. Please let us know how we can help with your products.`} /></div></td></tr>)}</tbody></table></div>}
    </div>
    <Pagination total={rows.length} page={currentPage} pageSize={pageSize} onPageChange={setPage} />
  </section>
}
