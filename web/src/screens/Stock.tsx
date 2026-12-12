import { useEffect, useRef, useState, type FormEvent } from 'react'
import { cancel, confirm, correctReceipt, createItem, getInventory, getInventoryAttention, getMovements, getSuppliers, parseApiDate, receiveStock, transferStock, updateItem, type AttentionItem, type Movement, type ReceiveResult, type RecordId, type Reply, type StockItem, type SupplierProfile } from '../api'
import DataButtons from '../components/DataButtons'
import Pagination from '../components/Pagination'

const ACTIONS = {
  bring_from_godown: ['Bring from godown', 'move'],
  reorder_from_supplier: ['Reorder from supplier', 'reorder'],
  both: ['Bring + reorder', 'both'],
  none: ['OK', 'ok'],
} as const

export default function Stock({ onPurchase, onDetails }: { onPurchase: (productId: RecordId) => void; onDetails?: (productId: RecordId) => void }) {
  const [items, setItems] = useState<StockItem[]>([])
  const [attention, setAttention] = useState<AttentionItem[]>([])
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([])
  const [movements, setMovements] = useState<Movement[]>([])
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [showAttention, setShowAttention] = useState(true)
  const [supplierFilter, setSupplierFilter] = useState('')
  const [actionFilter, setActionFilter] = useState<'' | keyof typeof ACTIONS>('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [receipt, setReceipt] = useState<ReceiveResult | null>(null)
  const [itemId, setItemId] = useState('')
  const [quantity, setQuantity] = useState('')
  const [location, setLocation] = useState<'showcase' | 'godown'>('godown')
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<StockItem | null>(null)
  const [proposal, setProposal] = useState<Reply['proposal'] | null>(null)
  const [moveFrom, setMoveFrom] = useState<'showcase' | 'godown'>('godown')
  const [moveQty, setMoveQty] = useState('')
  const [moveItemId, setMoveItemId] = useState('')
  const [saved, setSaved] = useState('')
  const transferKey = useRef<{ proposalId: RecordId; key: string } | null>(null)
  const receiveKey = useRef<{ signature: string; key: string } | null>(null)
  const correctionKey = useRef<{ signature: string; key: string } | null>(null)

  async function saveCorrection(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const id = String(data.get('receipt'))
    const total = Number(data.get('total'))
    const reason = String(data.get('reason') || '').trim()
    if (!id || !Number.isFinite(total) || total < 0 || !reason || data.get('approved') !== 'on') return
    const signature = JSON.stringify({ id, total, reason })
    if (correctionKey.current?.signature !== signature) correctionKey.current = { signature, key: crypto.randomUUID() }
    setBusy(true); setError(''); setSaved('')
    try {
      const result = await correctReceipt(id, total, reason, correctionKey.current.key)
      correctionKey.current = null; form.reset(); setReceipt(null)
      setSaved(result.replayed ? 'This receipt correction was already saved.' : `Receipt corrected. Stock change: ${result.delta}.`)
      await refresh()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not correct the receipt.') }
    finally { setBusy(false) }
  }

  // Header row only, so nothing made-up can be imported by mistake.
  function downloadTemplate() {
    const csv = 'name,brand,base_unit,size_value,size_unit,variant,product_code,current_selling_price,tax_rate,reorder_level,opening_stock,aliases,description\n'
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
    const link = document.createElement('a'); link.href = url; link.download = 'munshi-products-template.csv'; link.click(); URL.revokeObjectURL(url)
  }

  async function refresh() {
    setBusy(true); setError('')
    try { const [rows, needsAttention, history] = await Promise.all([getInventory(''), getInventoryAttention(), getMovements()]); setItems(rows); setAttention(needsAttention); setMovements(history) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load stock.') }
    finally { setBusy(false) }
  }
  useEffect(() => { void refresh(); void getSuppliers().then(setSuppliers).catch(() => undefined) }, [])

  async function receive(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const qty = Number(quantity)
    if (!itemId || !Number.isFinite(qty) || qty <= 0) { setError('Choose an item and enter a quantity greater than zero.'); return }
    const lotFormEl = event.currentTarget; const lotForm = new FormData(lotFormEl)
    const lot = { unit_cost: lotForm.get('cost') ? Number(lotForm.get('cost')) : null, expiry_date: String(lotForm.get('expiry') || '') || null }
    const signature = JSON.stringify({ itemId, qty, location, ...lot })
    if (receiveKey.current?.signature !== signature) receiveKey.current = { signature, key: crypto.randomUUID() }
    setBusy(true); setError(''); setReceipt(null)
    try { const result = await receiveStock(itemId, qty, location, receiveKey.current.key, lot); receiveKey.current = null; lotFormEl.reset(); setReceipt(result); setQuantity(''); await refresh() }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not receive this stock.') }
    finally { setBusy(false) }
  }
  async function saveItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setSaved('')
    const form = new FormData(event.currentTarget)
    const name = String(form.get('name') ?? '').trim()
    const size = String(form.get('size') ?? '').trim() || null
    const brand = String(form.get('brand') ?? '').trim()
    const priceValue = String(form.get('price') ?? '').trim()
    const reorder = Number(form.get('reorder') || 0)
    const aliases = String(form.get('aliases') ?? '').split(',').map(value => value.trim()).filter(Boolean)
    if (!name || !brand || !Number.isInteger(reorder) || reorder < 0 || (priceValue && (!Number.isInteger(Number(priceValue)) || Number(priceValue) < 0))) { setError('Enter a product name, Brand / Company, a whole nonnegative reorder level, and a valid optional price.'); setBusy(false); return }
    const data = { name, brand, size, unit: String(form.get('unit') || 'pcs'), price_inr: priceValue ? Number(priceValue) : null, tax_rate: form.get('gst') ? Number(form.get('gst')) : null, reorder_level: reorder, supplier_id: String(form.get('supplier') || '') || null, aliases, ...(editing ? {} : { showcase: 0, godown: 0 }) }
    try { if (editing) await updateItem(editing.id, data); else await createItem(data); setAdding(false); setEditing(null); setSaved(editing ? 'Product updated.' : 'Product added with zero starting stock.'); await refresh() }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not save the product.') }
    finally { setBusy(false) }
  }
  async function prepareTransfer(event: FormEvent) {
    event.preventDefault(); const qty = Number(moveQty)
    if (!moveItemId || !Number.isInteger(qty) || qty < 1) { setError('Choose an item and a positive whole quantity.'); return }
    setBusy(true); setError('')
    try { const result = await transferStock(moveItemId, qty, moveFrom, moveFrom === 'godown' ? 'showcase' : 'godown'); if (!result.proposal) setError(result.reply_en || 'The backend did not prepare a transfer.'); else setProposal(result.proposal) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not prepare the transfer.') }
    finally { setBusy(false) }
  }
  async function resolveTransfer(accept: boolean) {
    if (!proposal) return
    setBusy(true); setError('')
    try {
      if (accept && String(transferKey.current?.proposalId) !== String(proposal.id)) transferKey.current = { proposalId: proposal.id, key: crypto.randomUUID() }
      const result = accept ? await confirm(proposal.id, transferKey.current!.key) : await cancel(proposal.id)
      if (!accept || result.ok !== false) { setProposal(null); transferKey.current = null; setSaved(accept ? result.reply_en : 'Transfer cancelled.'); await refresh() }
      else setError(result.reply_en || 'The transfer could not be completed.')
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not complete the transfer.') }
    finally { setBusy(false) }
  }

  const receiptRows = movements.filter(row => row.reason === 'receipt')
  const byId = new Map(attention.map(row => [row.id, row]))
  const term = query.trim().toLowerCase()
  const actionKey = (item: StockItem) => byId.get(item.id)?.recommended_action ?? 'none'
  const supplierNames = [...new Set(items.map(item => item.supplier).filter((name): name is string => Boolean(name)))].sort()
  const filtering = Boolean(term || supplierFilter || actionFilter)
  const visibleItems = (showAttention ? attention : items).filter(item =>
    (!term || `${item.id} P${String(item.id).padStart(3, '0')} ${item.label} ${item.brand ?? ''} ${item.supplier ?? ''}`.toLowerCase().includes(term))
    && (!supplierFilter || (supplierFilter === '-' ? !item.supplier : item.supplier === supplierFilter))
    && (!actionFilter || actionKey(item) === actionFilter))
  const pageSize = 10
  const currentPage = Math.min(page, Math.max(1, Math.ceil(visibleItems.length / pageSize)))
  const pageItems = visibleItems.slice((currentPage - 1) * pageSize, currentPage * pageSize)
  const showcaseLow = attention.filter(row => row.showcase_restock).length
  const supplierLow = attention.filter(row => row.supplier_reorder).length
  const action = (item: StockItem) => ACTIONS[actionKey(item)]
  const need = (item: StockItem) => {
    const row = byId.get(item.id)
    const parts = [row?.showcase_restock_qty ? `${row.showcase_restock_qty} to showcase` : '', row?.supplier_reorder_qty ? `${row.supplier_reorder_qty} to order` : ''].filter(Boolean)
    return parts.join(' · ') || '—'
  }
  return <section className="data-screen stock-screen"><div className="screen-heading"><div><span className="eyebrow">SHOP INVENTORY</span><h2>Stock</h2></div><div className="row-actions"><button className="refresh" onClick={() => void refresh()} disabled={busy}>Refresh</button><button className="primary-action" onClick={() => { setAdding(true); setEditing(null) }}>Add product</button></div></div>
    <DataButtons exports={[{ module: 'inventory', label: 'stock' }, { module: 'lots', label: 'lots' }]} />
    <div className="stock-stats"><article className="stat-tile total"><span>Total products</span><b>{items.length}</b></article><article className="stat-tile showcase"><span>Showcase low</span><b>{showcaseLow}</b></article><article className="stat-tile supplier"><span>Reorder from supplier</span><b>{supplierLow}</b></article><article className="stat-tile replenish"><span>Need action</span><b>{attention.length}</b></article></div>
    <div className="stock-tabs" role="tablist" aria-label="Stock views"><button role="tab" aria-selected={showAttention} className={showAttention ? 'active' : ''} onClick={() => setShowAttention(true)}>Replenishment ({attention.length})</button><button role="tab" aria-selected={!showAttention} className={showAttention ? '' : 'active'} onClick={() => setShowAttention(false)}>All inventory ({items.length})</button></div>
    <form className="stock-search" onSubmit={event => { event.preventDefault(); void refresh() }}><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search by product, brand or supplier" aria-label="Search stock"/><button disabled={busy}>Refresh</button></form>
    <div className="stock-filters"><label>Supplier<select aria-label="Filter by supplier" value={supplierFilter} onChange={event => setSupplierFilter(event.target.value)}><option value="">All suppliers</option>{supplierNames.map(name => <option key={name} value={name}>{name}</option>)}<option value="-">No supplier</option></select></label><label>Action<select aria-label="Filter by action" value={actionFilter} onChange={event => setActionFilter(event.target.value as '' | keyof typeof ACTIONS)}><option value="">All actions</option>{(Object.keys(ACTIONS) as (keyof typeof ACTIONS)[]).map(key => <option key={key} value={key}>{ACTIONS[key][0]}</option>)}</select></label>{filtering && <button type="button" className="refresh" onClick={() => { setQuery(''); setSupplierFilter(''); setActionFilter('') }}>Clear filters</button>}<span className="filter-count" aria-live="polite">Showing {visibleItems.length} of {(showAttention ? attention : items).length}</span></div>
    {(adding || editing) && <form className="receive-form contact-form product-form" onSubmit={event => void saveItem(event)}><h3>{editing ? `Edit ${editing.label}` : 'Add product'}</h3><label>Product name<input name="name" required defaultValue={editing?.name ?? ''} /></label><label>Brand / Company<input name="brand" required maxLength={200} placeholder="e.g. Parle, Britannia, Aashirvaad" defaultValue={editing?.brand ?? ''} /></label><label>Size<input name="size" defaultValue={editing?.size ?? ''} /></label><label>Unit<input name="unit" defaultValue={editing?.unit ?? 'pcs'} /></label><label>Price (₹, optional)<input name="price" type="number" min="0" step="1" defaultValue={editing?.price_inr ?? ''} /></label><label>Reorder level<input name="reorder" type="number" min="0" step="1" defaultValue={editing?.reorder_level ?? 0} /></label><label>GST (%)<input name="gst" type="number" min="0" max="100" step="0.01" defaultValue={editing?.tax_rate ?? ''} /></label><label>Supplier<select name="supplier" defaultValue={editing?.supplier_id ?? ''}><option value="">No supplier</option>{suppliers.map(supplier => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}</select></label><label>Aliases, comma separated<input name="aliases" defaultValue={editing?.aliases?.join(', ') ?? ''} /></label><div className="row-actions"><button className="primary-action" disabled={busy}>{busy ? 'Saving…' : 'Save product'}</button><button type="button" className="refresh" onClick={() => { setAdding(false); setEditing(null) }}>Cancel</button></div></form>}{saved && <p className="success-card" role="status">{saved}</p>}
    {busy && !items.length && <p className="status-card">Loading stock…</p>}{error && <p className="error-card" role="alert">{error}</p>}{!busy && !error && !items.length && <div className="empty-card"><strong>Your shop is empty.</strong><p>Import your item list from a CSV or Excel file and Munshi builds your catalogue from it. Name, brand and unit are needed for each item. Add an opening_stock column to start with the quantity you have on the shelf.</p><div className="row-actions"><DataButtons exports={[]} importModule="products" onImported={() => void refresh()} /><button type="button" className="small-action" onClick={downloadTemplate}>Download CSV template</button></div><p>Want to look around first? Settings has a button that loads a demo shop.</p></div>}{!busy && !error && items.length > 0 && !visibleItems.length && <p className="empty-card">{showAttention && !filtering ? 'Nothing needs action. Stock levels look healthy.' : 'No products match these filters.'}</p>}
    {visibleItems.length > 0 && <div className="stock-table-wrap"><table className="stock-table"><thead><tr><th>ID</th><th>Product</th><th>Showcase</th><th>Godown</th><th>Total</th><th>Need</th><th>Action</th><th>Supplier</th><th>Price</th><th>Actions</th></tr></thead><tbody>{pageItems.map(item => <tr key={item.id} className={item.low ? 'low-row' : ''}><td>{typeof item.id === 'number' ? `P${String(item.id).padStart(3, '0')}` : `P${String(item.id).slice(0, 8).toUpperCase()}`}</td><th scope="row">{item.label} · {item.brand || 'Brand not set'}<small>{item.unit} · reorder at {item.reorder_level}</small></th><td>{item.showcase}</td><td>{item.godown}</td><td><b>{item.total}</b></td><td>{need(item)}</td><td><span className={`action-chip ${action(item)[1]}`}>{action(item)[0]}</span></td><td>{item.supplier || '—'}</td><td>{item.price_inr == null ? 'Unknown' : `₹${item.price_inr}`}</td><td><div className="row-actions">{onDetails && <button className="small-action" onClick={() => onDetails(item.id)}>Details</button>}<button className="small-action" onClick={() => onPurchase(item.id)}>Purchase</button><button className="small-action" onClick={() => { setEditing(item); setAdding(false) }}>Edit</button></div></td></tr>)}</tbody></table></div>}
    <Pagination total={visibleItems.length} page={currentPage} pageSize={pageSize} onPageChange={setPage} />
    <section className="data-section"><h3>Correct a receipt</h3><p>Enter the intended total, not an additional quantity. Zero reverses an untouched receipt. Sold or transferred stock must be resolved first. Original history is retained. Recent receipts are listed below.</p>
      <form className="receive-form" onSubmit={event => void saveCorrection(event)}>
        <label>Original receipt<select name="receipt" required><option value="">Choose a receipt</option>{receiptRows.map(row => <option key={row.id} value={row.id}>{row.item} · {row.to} · {parseApiDate(row.created_at).toLocaleString('en-IN')} · originally {row.qty}</option>)}</select></label>
        <label>Intended total<input name="total" type="number" required min="0" step="0.001" /></label>
        <label>Reason<input name="reason" required maxLength={1000} /></label>
        <label><input name="approved" type="checkbox" required /> I approve replacing this receipt's total and adjusting stock.</label>
        <button className="primary-action" disabled={busy || !receiptRows.length}>Confirm receipt correction</button>
      </form>
    </section>
    <section className="data-section"><h3>Receive stock</h3><p className="settings-description">Each recorded arrival gets its own internal lot. Add an expiry date and cost when known. Customers waiting for the item are listed for a callback.</p><form className="receive-form" onSubmit={event => void receive(event)}><label>Item<select required value={itemId} onChange={event => setItemId(event.target.value)}><option value="">Choose an item</option>{items.map(item => <option key={item.id} value={item.id}>{item.label} · {item.brand || 'Brand not set'}</option>)}</select></label><label>Quantity<input required type="number" min="0.001" step="any" inputMode="decimal" value={quantity} onChange={event => setQuantity(event.target.value)} /></label><label>Location<select value={location} onChange={event => setLocation(event.target.value as 'showcase' | 'godown')}><option value="godown">Godown</option><option value="showcase">Showcase</option></select></label><label>Unit cost ₹ (optional)<input name="cost" type="number" min="0" step="0.0001" /></label><label>Expiry date (optional)<input name="expiry" type="date" /></label><button className="primary-action" disabled={busy || !items.length}>{busy ? 'Saving…' : 'Receive stock'}</button></form></section>
    <section className="data-section"><h3>Move between locations</h3><p className="settings-description">Move stock between the showcase and godown.</p><form className="receive-form" onSubmit={event => void prepareTransfer(event)}><label>Item<select required value={moveItemId} onChange={event => setMoveItemId(event.target.value)}><option value="">Choose an item</option>{items.map(item => <option key={item.id} value={item.id}>{item.label} · {item.brand || 'Brand not set'}</option>)}</select></label><label>Quantity<input required min="1" step="1" type="number" value={moveQty} onChange={event => setMoveQty(event.target.value)} /></label><label>Move from<select value={moveFrom} onChange={event => setMoveFrom(event.target.value as 'showcase' | 'godown')}><option value="godown">Godown → Showcase</option><option value="showcase">Showcase → Godown</option></select></label><button className="primary-action" disabled={busy}>Prepare transfer</button></form></section>
    {proposal && <article className="confirm-card"><p>Move {proposal.qty} {proposal.unit} {proposal.item_label}</p><p className="confirm-route">{proposal.from} → {proposal.to}</p><div className="actions"><button disabled={busy} onClick={() => void resolveTransfer(true)}>Confirm move</button><button className="cancel" disabled={busy} onClick={() => void resolveTransfer(false)}>Cancel</button></div></article>}
    {receipt && <article className="success-card" role="status"><strong>Stock received</strong><p>Showcase: {receipt.balances.showcase} · Godown: {receipt.balances.godown} · Total: {receipt.balances.total}</p>{receipt.callbacks.length > 0 && <><h3>Customers to call</h3>{receipt.callbacks.map(callback => <p key={callback.id}>{callback.customer || 'Customer'} · {callback.item}: {callback.reply_en}</p>)}</>}</article>}
    <section className="data-section"><h3>Recent stock movements</h3>{movements.length ? <div className="stock-table-wrap"><table className="stock-table"><thead><tr><th>Date</th><th>Item</th><th>Reason</th><th>Qty</th><th>From</th><th>To</th></tr></thead><tbody>{movements.slice(0, 10).map(row => <tr key={row.id}><td>{parseApiDate(row.created_at).toLocaleString('en-IN')}</td><th scope="row">{row.item}<small>{row.brand || ''}</small></th><td>{row.reason}</td><td>{row.qty}</td><td>{row.from || 'New'}</td><td>{row.to || 'Recorded'}</td></tr>)}</tbody></table></div> : <p className="empty-note">No stock movements recorded.</p>}</section>
  </section>
}
