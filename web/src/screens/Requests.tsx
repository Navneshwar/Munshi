import { useEffect, useState, type FormEvent } from 'react'
import { createRequest, getCustomers, getItems, getRequest, getRequests, markCalled, parseApiDate, undoRequest, updateRequestStatus, type CustomerProfile, type RecordId, type RequestItem, type StockItem } from '../api'
import DataButtons from '../components/DataButtons'
import Pagination from '../components/Pagination'
import { money } from '../components/ui'

type Filter = '' | 'waiting' | 'arrived' | 'called'
export default function Requests() {
  const [items, setItems] = useState<RequestItem[]>([])
  const [customers, setCustomers] = useState<CustomerProfile[]>([])
  const [products, setProducts] = useState<StockItem[]>([])
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [filter, setFilter] = useState<Filter>('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [now, setNow] = useState(Date.now())
  const [expanded, setExpanded] = useState<RecordId | null>(null)
  const [history, setHistory] = useState<{ from_status: string | null; to_status: string; created_at: string }[]>([])
  const [whatsappOpened, setWhatsappOpened] = useState<Record<string, boolean>>({})
  const [adding, setAdding] = useState(false)
  const [customerId, setCustomerId] = useState('')
  const [itemText, setItemText] = useState('')
  const [itemId, setItemId] = useState('')
  const [count, setCount] = useState('1')
  async function refresh(search = query, status = filter) { setBusy(true); setError(''); try { setItems(await getRequests(search, status || undefined)) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load requests.') } finally { setBusy(false) } }
  useEffect(() => { void refresh('', '') }, [])
  useEffect(() => { void Promise.all([getCustomers(), getItems()]).then(([people, stock]) => { setCustomers(people); setProducts(stock) }).catch(() => undefined) }, [])
  useEffect(() => { if (!items.some(item => item.status === 'waiting')) return; const timer = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(timer) }, [items])

  async function update(id: RecordId, action: 'called' | 'arrived' | 'undo') { setBusy(true); setError(''); try { if (action === 'called') await markCalled(id); else if (action === 'arrived') await updateRequestStatus(id, 'arrived'); else await undoRequest(id); await refresh() } catch (e) { setError(e instanceof Error ? e.message : 'Could not update this request.') } finally { setBusy(false) } }
  async function add(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try {
      const amount = Number(count)
      if (!Number.isInteger(amount) || amount < 1) throw new Error('Enter a positive whole quantity.')
      if (!itemId && !itemText.trim()) throw new Error('Choose an item or enter the product name.')
      await createRequest({ customer_id: customerId || null, item_id: itemId || null, item_text: itemId ? undefined : itemText.trim(), count: amount })
      setAdding(false); setCustomerId(''); setItemId(''); setItemText(''); setCount('1'); await refresh()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not save this request.') }
    finally { setBusy(false) }
  }
  async function showHistory(id: RecordId) {
    setError('')
    try { const detail = await getRequest(id); setHistory(detail.history); setExpanded(String(expanded) === String(id) ? null : id) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load request history.') }
  }

  const pageSize = 10
  const currentPage = Math.min(page, Math.max(1, Math.ceil(items.length / pageSize)))
  const pageItems = items.slice((currentPage - 1) * pageSize, currentPage * pageSize)

  return <section className="data-screen"><div className="screen-heading"><div><span className="eyebrow">CUSTOMER FOLLOW-UP</span><h2>Requests</h2></div><div className="row-actions"><button className="refresh" onClick={() => void refresh()} disabled={busy}>Refresh</button><button className="primary-action" onClick={() => setAdding(value => !value)}>Add request</button></div></div>
    <DataButtons exports={[{ module: 'requests', label: 'requests' }]} />
    <form className="stock-search" onSubmit={event => { event.preventDefault(); void refresh() }}><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search customer or item" aria-label="Search requests"/><select aria-label="Filter requests" value={filter} onChange={event => { setFilter(event.target.value as Filter) }}><option value="">Active requests</option><option value="waiting">Waiting</option><option value="arrived">Arrived</option><option value="called">Called</option></select><button disabled={busy}>Search</button></form>
    {adding && <form className="receive-form contact-form" onSubmit={event => void add(event)}><h3>Record customer request</h3><label>Customer<select value={customerId} onChange={event => setCustomerId(event.target.value)}><option value="">Unknown customer</option>{customers.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}</select></label><label>Known product<select value={itemId} onChange={event => setItemId(event.target.value)}><option value="">Enter product name below</option>{products.map(product => <option key={product.id} value={product.id}>{product.label}</option>)}</select></label>{!itemId && <label>Product name<input required value={itemText} onChange={event => setItemText(event.target.value)} /></label>}<label>Quantity<input required min="1" step="1" type="number" value={count} onChange={event => setCount(event.target.value)} /></label><div className="row-actions"><button className="primary-action" disabled={busy}>{busy ? 'Saving…' : 'Save request'}</button><button type="button" className="refresh" onClick={() => setAdding(false)}>Cancel</button></div></form>}
    {busy && !items.length && <p className="status-card">Loading requests…</p>}{error && <p className="error-card" role="alert">{error}</p>}{!busy && !error && !items.length && <p className="empty-card">No customer requests found.</p>}
    {pageItems.length > 0 && <div className="request-rows" role="table" aria-label="Customer requests"><div className="request-row request-head" role="row"><span role="columnheader">Customer</span><span role="columnheader">Item</span><span role="columnheader">Qty · value</span><span role="columnheader">Status</span><span role="columnheader">Added</span><span role="columnheader">Actions</span></div>{pageItems.map(item => {
      const createdAt = parseApiDate(item.created_at).getTime()
      const undoSeconds = Math.max(0, Math.ceil((10000 - (now - createdAt)) / 1000))
      const phone = item.customer_phone?.replace(/\D/g, '')
      const message = `Hello ${item.customer || 'there'}, ${item.item}${item.size ? ` ${item.size}` : ''} is now available at our shop. Please let us know when you would like to collect it.`
      const waLink = phone ? `https://wa.me/${phone}?text=${encodeURIComponent(message)}` : null
      return <article className="request-row" role="row" key={item.id}><strong role="cell">{item.customer || 'Customer'}</strong><span role="cell" data-label="Item">{item.item}{item.size ? ` · ${item.size}` : ''}</span><span role="cell" data-label="Qty">{item.count == null ? 'Qty unknown' : item.count} · {item.value_inr == null ? 'value unknown' : `${money(Number(item.value_inr))}`}</span><span role="cell"><span className={`status-chip ${item.status}`}>{item.status}</span></span><span role="cell" data-label="Added">{parseApiDate(item.created_at).toLocaleDateString('en-IN')}{item.arrived_at && <small>Arrived {parseApiDate(item.arrived_at).toLocaleDateString('en-IN')}</small>}{item.called_at && <small>WhatsApp sent {parseApiDate(item.called_at).toLocaleDateString('en-IN')}</small>}</span><div role="cell" className="row-actions">{item.status === 'arrived' && waLink && <div className="request-whatsapp"><pre className="whatsapp-message-preview">{message}</pre><a className="row-action-link" href={waLink} target="_blank" rel="noreferrer" onClick={() => setWhatsappOpened(current => ({ ...current, [String(item.id)]: true }))}>Send on WhatsApp</a><button disabled={busy || !whatsappOpened[String(item.id)]} onClick={() => void update(item.id, 'called')}>Sent</button></div>}{item.status === 'arrived' && !waLink && <span>Add customer WhatsApp number to send an update.</span>}{item.status === 'waiting' && <button disabled={busy} onClick={() => void update(item.id, 'arrived')}>Mark arrived</button>}{item.status === 'waiting' && undoSeconds > 0 && <button className="secondary" disabled={busy} onClick={() => void update(item.id, 'undo')}>Undo ({undoSeconds}s)</button>}<button className="secondary" onClick={() => void showHistory(item.id)}>History</button></div>{String(expanded) === String(item.id) && <div className="contact-history request-history"><strong>Status history</strong>{history.map((entry, index) => <p key={`${entry.created_at}-${index}`}>{entry.from_status ?? 'Created'} → {entry.to_status} · {parseApiDate(entry.created_at).toLocaleString('en-IN')}</p>)}</div>}</article>
    })}</div>}<Pagination total={items.length} page={currentPage} pageSize={pageSize} onPageChange={setPage} />
  </section>
}
