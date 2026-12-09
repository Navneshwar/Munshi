import { useEffect, useRef, useState } from 'react'
import { cancelBill, completeBill, createBill, getBills, getCustomers, getItems, parseApiDate, type Bill, type CustomerProfile, type RecordId, type StockItem } from '../api'
import Pagination from '../components/Pagination'

type Line = { item_id: RecordId; qty: number }
export default function Billing() {
  const [items, setItems] = useState<StockItem[]>([])
  const [customers, setCustomers] = useState<CustomerProfile[]>([])
  const [history, setHistory] = useState<Bill[]>([])
  const [historyPage, setHistoryPage] = useState(1)
  const [lines, setLines] = useState<Line[]>([])
  const [itemId, setItemId] = useState('')
  const [productQuery, setProductQuery] = useState('')
  const [qty, setQty] = useState('1')
  const [customerId, setCustomerId] = useState('')
  const [draft, setDraft] = useState<Bill | null>(null)
  const [selected, setSelected] = useState<Bill | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const draftKey = useRef<{ signature: string; key: string } | null>(null)

  async function refreshHistory() { setHistory(await getBills()) }
  useEffect(() => { void Promise.all([getItems(), getCustomers(), getBills()]).then(([products, people, bills]) => { setItems(products); setCustomers(people); setHistory(bills) }).catch(reason => setError(reason instanceof Error ? reason.message : 'Could not load billing data.')) }, [])

  function addLine() {
    const quantity = Number(qty)
    if (!itemId || !Number.isInteger(quantity) || quantity < 1) { setError('Choose a product and a positive whole quantity.'); return }
    const product = items.find(row => String(row.id) === itemId)
    if (!product || product.price_inr == null || product.price_inr < 0) { setError('This product needs a known price before it can be billed.'); return }
    setError(''); setLines(current => [...current, { item_id: itemId, qty: quantity }]); setQty('1')
  }
  async function saveDraft() {
    if (!lines.length) { setError('Add at least one product to the bill.'); return }
    setBusy(true); setError('')
    try {
      const signature = JSON.stringify({ customerId, lines })
      if (!draftKey.current || draftKey.current.signature !== signature) draftKey.current = { signature, key: crypto.randomUUID() }
      const saved = await createBill({ idempotency_key: draftKey.current.key, customer_id: customerId || null, lines })
      setDraft(saved); setSelected(null); draftKey.current = null
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not save the bill draft.') }
    finally { setBusy(false) }
  }
  async function finishBill() {
    if (!draft) return
    setBusy(true); setError('')
    try {
      const completed = await completeBill(draft.id)
      if (completed.status !== 'completed') throw new Error('Munshi has not confirmed bill completion yet.')
      setDraft(null); setLines([]); setCustomerId(''); setSelected(completed)
      const [bills, products] = await Promise.all([getBills(), getItems()])
      setHistory(bills); setItems(products)
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not complete this bill.'); try { setItems(await getItems()) } catch { /* Preserve the billing error when stock refresh also fails. */ } }
    finally { setBusy(false) }
  }

  async function discardDraftForEdit() {
    if (!draft || !window.confirm('Cancel this saved draft and return to editing?')) return
    setBusy(true); setError('')
    try { await cancelBill(draft.id); setDraft(null) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not cancel the saved draft.') }
    finally { setBusy(false) }
  }

  const visibleBill = draft ?? selected
  const historyPageSize = 10
  const currentHistoryPage = Math.min(historyPage, Math.max(1, Math.ceil(history.length / historyPageSize)))
  const visibleHistory = history.slice((currentHistoryPage - 1) * historyPageSize, currentHistoryPage * historyPageSize)
  return <section className="data-screen billing-screen"><div className="screen-heading"><div><span className="eyebrow">SHOP COUNTER</span><h2>Billing</h2></div><button className="refresh" disabled={busy} onClick={() => { setBusy(true); setError(''); void refreshHistory().catch(reason => setError(reason instanceof Error ? reason.message : 'Could not refresh bills.')).finally(() => setBusy(false)) }}>Refresh</button></div>
    {error && <p className="error-card" role="alert">{error}</p>}
    {!draft && <section className="data-section"><h3>New bill</h3><label className="field-label">Customer (optional)<select value={customerId} onChange={event => setCustomerId(event.target.value)}><option value="">Walk-in customer</option>{customers.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}</select></label>
      <div className="bill-add-line"><label className="field-label">Find product<input aria-label="Search products" value={productQuery} onChange={event => setProductQuery(event.target.value)} placeholder="Name or item ID" /></label><label className="field-label">Product<select value={itemId} onChange={event => setItemId(event.target.value)}><option value="">Choose a product</option>{items.filter(product => `${product.id} ${product.label}`.toLowerCase().includes(productQuery.toLowerCase())).map(product => <option key={product.id} value={product.id}>{product.label} · {product.price_inr == null ? 'Price unknown' : `₹${product.price_inr}`}</option>)}</select></label><label className="field-label">Qty<input type="number" min="1" step="1" value={qty} onChange={event => setQty(event.target.value)} /></label><button onClick={addLine}>Add line</button></div>
      {lines.map((line, index) => { const product = items.find(row => String(row.id) === String(line.item_id)); return <article className="data-row bill-line" key={`${line.item_id}-${index}`}><strong>{product?.label ?? `Item ${line.item_id}`}</strong><label>Qty<input aria-label={`Quantity for ${product?.label ?? `item ${line.item_id}`}`} type="number" min="1" step="1" value={line.qty} onChange={event => { const value = Number(event.target.value); if (Number.isInteger(value) && value > 0) setLines(current => current.map((entry, i) => i === index ? { ...entry, qty: value } : entry)) }} /></label><span>{product?.price_inr == null ? 'Price unknown' : `${line.qty} × ₹${product.price_inr} = ₹${line.qty * product.price_inr}`}</span><button className="inline-action" onClick={() => setLines(current => current.filter((_, i) => i !== index))}>Remove</button></article>})}
      <button className="primary-action" disabled={busy || lines.length === 0} onClick={() => void saveDraft()}>{busy ? 'Saving draft…' : 'Review bill'}</button>
    </section>}
    {draft && <section className="data-section bill-waiting"><h3>New bill</h3><p className="empty-note">Draft #{draft.id} is ready. Check it, then complete the bill or go back to edit it.</p></section>}
    {visibleBill && <article className={`data-card bill-review ${visibleBill.status}`}><div className="card-top"><strong>{visibleBill.status === 'draft' ? `Review saved draft #${visibleBill.id}` : `Completed bill #${visibleBill.id}`}</strong>{visibleBill.customer && <span>{visibleBill.customer}</span>}</div><div className="bill-lines">{visibleBill.lines.map(line => <div className="data-row" key={line.id}><strong>{line.label}</strong><span>{line.qty} × ₹{line.unit_price_inr} · ₹{line.amount_inr}</span></div>)}</div><p className="bill-total">Total ₹{visibleBill.total_inr.toLocaleString('en-IN')}</p>{draft && <><p>Stock changes only after you complete this bill. Completion uses showcase stock.</p><button className="primary-action" disabled={busy} onClick={() => void finishBill()}>{busy ? 'Completing…' : 'Complete bill'}</button><button className="small-action bill-edit" disabled={busy} onClick={() => void discardDraftForEdit()}>Cancel draft and edit</button></>}</article>}
    <section className="data-section"><h3>Completed bill history</h3>{!history.length ? <p className="empty-note">No completed bills yet.</p> : <>
      <div className="bill-history-table-wrap"><table className="bill-history-table" aria-label="Completed bill history"><thead><tr><th>Bill</th><th>Customer</th><th>Completed</th><th>Items</th><th>Total</th><th></th></tr></thead><tbody>{visibleHistory.map(bill => <tr key={bill.id}><th scope="row">#{bill.id}</th><td>{bill.customer || 'Walk-in'}</td><td>{bill.completed_at ? parseApiDate(bill.completed_at).toLocaleString('en-IN') : '—'}</td><td>{bill.lines.reduce((total, line) => total + line.qty, 0)}</td><td>₹{bill.total_inr.toLocaleString('en-IN')}</td><td><button className="small-action" onClick={() => { setSelected(bill); setDraft(null) }}>View bill</button></td></tr>)}</tbody></table></div>
      <div className="bill-history-cards">{visibleHistory.map(bill => <button className="data-row bill-history" key={bill.id} onClick={() => { setSelected(bill); setDraft(null) }}><strong>Bill #{bill.id} · {bill.customer || 'Walk-in'}</strong><span>₹{bill.total_inr.toLocaleString('en-IN')} · {bill.completed_at ? parseApiDate(bill.completed_at).toLocaleString('en-IN') : ''}</span></button>)}</div><Pagination total={history.length} page={currentHistoryPage} pageSize={historyPageSize} onPageChange={setHistoryPage} />
    </>}</section>
  </section>
}
