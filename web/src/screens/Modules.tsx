import { Fragment, useEffect, useState, type FormEvent } from 'react'
import { allocatePayment, changeSellingPrice, commitImport, createCategory, createCatalogueProduct, createPurchase, downloadExport, getCatalogue, getCategories, getCustomerCredit, getCustomers, getPayments, getPurchase, getPurchases, getSupplierOutstanding, getSuppliers, getItems, getPriceHistory, postPurchase, previewImport, recordPayment, setCustomerCreditPolicy, updateCatalogueProduct, type CatalogueProduct, type Category, type CreditOutstanding, type ImportPreview, type Payment, type PurchaseBill, type RecordId, type StockItem, type SupplierOutstanding, type SupplierProfile } from '../api'
import { cancelReminder, completeReminder, createReminder, getReminderHistory, getReminders, snoozeReminder, updateReminder, type Reminder, type ReminderHistory } from '../api'
import { getAuditEvents, getProductInformation, type AuditEvent, type ProductInformation } from '../api'
import Pagination from '../components/Pagination'
import { BarList } from '../components/ui'

export type ModuleArea = 'catalogue' | 'product-info' | 'purchases' | 'payments' | 'data' | 'reminders' | 'logs'
const areaTitles: Record<ModuleArea, string> = { catalogue: 'Catalogue', 'product-info': 'Product information', purchases: 'Purchases', payments: 'Payments & credit', data: 'Import & export', reminders: 'Reminders', logs: 'Audit logs' }
export default function Modules({ initialArea = 'catalogue', standalone = false }: { initialArea?: ModuleArea; standalone?: boolean }) {
  const [area, setArea] = useState<ModuleArea>(initialArea)
  return <section className="data-screen">{standalone ? <div className="screen-heading"><div><span className="eyebrow">SHOP OPERATIONS</span><h2>{areaTitles[area]}</h2></div></div> : <div className="screen-heading"><div><span className="eyebrow">CATALOGUE · PURCHASING · DATA</span><h2>Shop operations</h2></div></div>}
    {!standalone && <div className="section-tabs" aria-label="Shop operations"><button aria-pressed={area === 'catalogue'} onClick={() => setArea('catalogue')}>Catalogue</button><button aria-pressed={area === 'product-info'} onClick={() => setArea('product-info')}>Product information</button><button aria-pressed={area === 'purchases'} onClick={() => setArea('purchases')}>Purchases</button><button aria-pressed={area === 'payments'} onClick={() => setArea('payments')}>Payments &amp; credit</button><button aria-pressed={area === 'data'} onClick={() => setArea('data')}>Import &amp; export</button><button aria-pressed={area === 'reminders'} onClick={() => setArea('reminders')}>Reminders</button><button aria-pressed={area === 'logs'} onClick={() => setArea('logs')}>Logs</button></div>}
    {area === 'catalogue' ? <Catalogue /> : area === 'product-info' ? <ProductInformationView /> : area === 'purchases' ? <Purchases /> : area === 'payments' ? <PaymentsCredit /> : area === 'data' ? <DataTools /> : area === 'reminders' ? <Reminders /> : <AuditLogs />}
  </section>
}

function Catalogue() {
  const [products, setProducts] = useState<CatalogueProduct[]>([])
  const [categories, setCategories] = useState<Category[]>([])
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [adding, setAdding] = useState(false)
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<RecordId | null>(null)
  const [history, setHistory] = useState<{ old_price: number | null; new_price: number; effective_at: string; source: string }[]>([])
  async function refresh(search = query) { setBusy(true); setError(''); try { const [rows, groups] = await Promise.all([getCatalogue(search), getCategories()]); setProducts(rows); setCategories(groups) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load catalogue.') } finally { setBusy(false) } }
  useEffect(() => { void refresh('') }, [])
  async function addProduct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const form = new FormData(formElement)
    const name = String(form.get('name') || '').trim(); const price = String(form.get('price') || '').trim()
    setBusy(true); setError('')
    try { await createCatalogueProduct({ name, base_unit: String(form.get('unit') || 'pcs'), brand: String(form.get('brand') || '') || null, product_code: String(form.get('code') || '') || null, size_value: form.get('size') ? Number(form.get('size')) : null, size_unit: String(form.get('sizeUnit') || '') || null, reorder_level: Number(form.get('reorder') || 0), current_selling_price: price ? Number(price) : null, aliases: String(form.get('aliases') || '').split(',').map(x => x.trim()).filter(Boolean), category_id: String(form.get('category') || '') || null }); formElement.reset(); setAdding(false); await refresh() }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not add this product.') } finally { setBusy(false) }
  }
  async function editPrice(product: CatalogueProduct) { const answer = window.prompt(`New selling price for ${product.name}`, String(product.current_selling_price ?? '')); if (answer == null || !answer.trim()) return; const price = Number(answer); if (!Number.isFinite(price) || price < 0) { setError('Enter a valid nonnegative price.'); return } setBusy(true); setError(''); try { await changeSellingPrice(product.id, price); await refresh() } catch (e) { setError(e instanceof Error ? e.message : 'Could not update price.') } finally { setBusy(false) } }
  async function showHistory(id: RecordId) { if (String(selected) === String(id)) { setSelected(null); return } setSelected(id); try { setHistory(await getPriceHistory(id)) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load price history.') } }
  async function addCategory() { const name = window.prompt('Category name'); if (!name?.trim()) return; setError(''); try { await createCategory(name.trim()); await refresh() } catch (e) { setError(e instanceof Error ? e.message : 'Could not add category.') } }
  const pageSize = 10
  const currentPage = Math.min(page, Math.max(1, Math.ceil(products.length / pageSize)))
  const pageProducts = products.slice((currentPage - 1) * pageSize, currentPage * pageSize)
  return <>
    <section className="data-section"><div className="card-top"><h3>Product catalogue</h3><div className="row-actions"><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button><button className="small-action" onClick={() => void addCategory()}>Add category</button><button className="primary-action" onClick={() => setAdding(value => !value)}>{adding ? 'Close form' : 'Add product'}</button></div></div>
      <form className="stock-search" onSubmit={e => { e.preventDefault(); void refresh() }}><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search name or product code" aria-label="Search catalogue"/><button disabled={busy}>Search</button></form>
      {error && <p className="error-card" role="alert">{error}</p>}
      {adding && <form className="receive-form" onSubmit={e => void addProduct(e)}><label>Product name<input name="name" required/></label><label>Category<select name="category"><option value="">No category</option>{categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label><label>Brand<input name="brand"/></label><label>Product code<input name="code"/></label><label>Size value<input name="size" type="number" min="0.001" step="any"/></label><label>Size unit<input name="sizeUnit" placeholder="inch, mm, litre"/></label><label>Base unit<input name="unit" defaultValue="pcs" required/></label><label>Selling price (₹)<input name="price" type="number" min="0" step="0.01"/></label><label>Reorder level<input name="reorder" type="number" min="0" step="any" defaultValue="0"/></label><label>Aliases<input name="aliases" placeholder="Comma separated"/></label><button className="primary-action" disabled={busy}>Add product to catalogue</button></form>}
      {!busy && products.length === 0 && <p className="empty-card">No catalogue products found.</p>}
      {products.length > 0 && <div className="catalogue-table-wrap"><table className="catalogue-table"><thead><tr><th>Product name</th><th>Category</th><th>Unit</th><th>Selling price</th><th>Reorder level</th><th>Status</th><th>Actions</th></tr></thead><tbody>{pageProducts.map(product => <Fragment key={product.id}><tr><th scope="row">{product.name}{product.product_code ? <small>{product.product_code}</small> : null}</th><td>{categories.find(category => String(category.id) === String(product.category_id))?.name ?? '—'}</td><td>{product.base_unit}</td><td>{product.current_selling_price == null ? 'Unknown' : `₹${product.current_selling_price.toLocaleString('en-IN')}`}</td><td>{product.reorder_level}</td><td><span className="status-chip">{product.status}</span></td><td><div className="directory-actions"><button className="small-action" onClick={() => void editPrice(product)}>Price</button><button className="small-action" onClick={() => void showHistory(product.id)}>History</button><button className="small-action" onClick={async () => { const status = product.status === 'active' ? 'inactive' : 'active'; try { await updateCatalogueProduct(product.id, { status }); await refresh() } catch (e) { setError(e instanceof Error ? e.message : 'Could not update product status.') } }}>{product.status === 'active' ? 'Deactivate' : 'Activate'}</button></div></td></tr>{String(selected) === String(product.id) && <tr><td colSpan={7}><strong>Selling price history</strong>{history.map((row, i) => <p key={`${row.effective_at}-${i}`}>{row.old_price == null ? 'Initial' : `₹${row.old_price}`} → ₹{row.new_price} · {row.source} · {new Date(row.effective_at).toLocaleString('en-IN')}</p>)}{!history.length && <p>No price changes recorded.</p>}</td></tr>}</Fragment>)}</tbody></table></div>}
      <Pagination total={products.length} page={currentPage} pageSize={pageSize} onPageChange={setPage} />
    </section>
  </>
}

function Purchases() {
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([]); const [products, setProducts] = useState<StockItem[]>([]); const [bills, setBills] = useState<PurchaseBill[]>([])
  const [bill, setBill] = useState<PurchaseBill | null>(null); const [error, setError] = useState(''); const [busy, setBusy] = useState(false); const [creating, setCreating] = useState(false); const [filter, setFilter] = useState<'all' | PurchaseBill['status']>('all'); const [page, setPage] = useState(1)
  async function refresh() { setBusy(true); setError(''); try { const [s, p, b] = await Promise.all([getSuppliers(), getItems(), getPurchases()]); setSuppliers(s); setProducts(p); setBills(b) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load purchases.') } finally { setBusy(false) } }
  useEffect(() => { void refresh() }, [])
  async function save(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const form = new FormData(event.currentTarget); const product = products.find(p => String(p.id) === String(form.get('product'))); if (!product) { setError('Choose a product.'); return } setBusy(true); setError(''); try { const saved = await createPurchase({ supplier_id: String(form.get('supplier')), bill_number: String(form.get('number') || '') || undefined, bill_date: String(form.get('date')), due_date: String(form.get('due') || '') || null, lines: [{ product_id: product.id, quantity: Number(form.get('qty')), unit: product.unit, unit_cost: Number(form.get('cost')), discount: Number(form.get('discount') || 0), tax: Number(form.get('tax') || 0) }] }); setBill(saved); setCreating(false); await refresh() } catch (e) { setError(e instanceof Error ? e.message : 'Could not save purchase draft.') } finally { setBusy(false) } }
  async function open(id: RecordId) { setError(''); try { setBill(await getPurchase(id)) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load purchase bill.') } }
  async function post() { if (!bill) return; if (!window.confirm('Post this supplier bill and receive all listed quantities into Godown?')) return; setBusy(true); setError(''); try { setBill(await postPurchase(bill.id)); await refresh() } catch (e) { setError(e instanceof Error ? e.message : 'Could not post purchase bill.') } finally { setBusy(false) } }
  const filteredBills = bills.filter(row => filter === 'all' || row.status === filter)
  const pageSize = 10; const currentPage = Math.min(page, Math.max(1, Math.ceil(filteredBills.length / pageSize)))
  const pageBills = filteredBills.slice((currentPage - 1) * pageSize, currentPage * pageSize)
  return <section className="data-section">
    <div className="card-top"><div><h3>Purchase history</h3><p className="settings-description">Create purchase drafts, review supplier bills and receive posted stock into Godown.</p></div><button className="primary-action" onClick={() => { setBill(null); setCreating(value => !value) }}>{creating ? 'Close form' : 'New Purchase'}</button></div>
    {error && <p className="error-card" role="alert">{error}</p>}
    {creating && !bill && <form className="receive-form" onSubmit={e => void save(e)}><label>Supplier<select required name="supplier"><option value="">Choose supplier</option>{suppliers.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label><label>Supplier bill number<input name="number"/></label><label>Bill date<input required name="date" type="date" defaultValue={new Date().toISOString().slice(0,10)}/></label><label>Due date<input name="due" type="date"/></label><label>Product<select required name="product"><option value="">Choose product</option>{products.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}</select></label><label>Quantity<input required name="qty" type="number" min="0.001" step="any" defaultValue="1"/></label><label>Unit cost (₹)<input required name="cost" type="number" min="0" step="0.0001"/></label><label>Discount (₹)<input name="discount" type="number" min="0" step="0.01" defaultValue="0"/></label><label>Tax (₹)<input name="tax" type="number" min="0" step="0.01" defaultValue="0"/></label><button className="primary-action" disabled={busy || !suppliers.length || !products.length}>Save purchase draft</button></form>}
    {bill && <article className="data-card"><div className="card-top"><strong>Purchase bill {bill.bill_number || `#${bill.id}`}</strong><span className={`status-chip ${bill.status}`}>{bill.status}</span></div><p>Bill date {bill.bill_date}{bill.due_date ? ` · Due ${bill.due_date}` : ''}</p>{bill.lines.map(line => <div className="data-row" key={line.id}><strong>{line.description_snapshot}</strong><span>{line.quantity} {line.unit} × ₹{line.unit_cost} · ₹{line.line_total}</span></div>)}<p>Subtotal ₹{bill.subtotal} · Discount ₹{bill.discount_total} · Tax ₹{bill.tax_total}</p><strong>Grand total ₹{bill.grand_total}</strong><div className="row-actions">{bill.status === 'draft' && <button className="primary-action" disabled={busy} onClick={() => void post()}>Post bill and receive stock</button>}<button className="refresh" onClick={() => { setBill(null); setCreating(false) }}>Back to purchases</button></div></article>}
    <div className="purchase-tabs section-tabs" aria-label="Purchase status">{(['all', 'draft', 'posted', 'cancelled'] as const).map(status => <button key={status} aria-pressed={filter === status} onClick={() => { setFilter(status); setPage(1) }}>{status === 'all' ? 'All purchases' : status === 'posted' ? 'Posted' : status[0].toUpperCase() + status.slice(1)}{status === 'all' ? ` (${bills.length})` : ` (${bills.filter(row => row.status === status).length})`}</button>)}</div>
    {!busy && !filteredBills.length && <p className="empty-note">No {filter === 'all' ? '' : `${filter} `}purchase bills recorded.</p>}
    {filteredBills.length > 0 && <div className="purchase-table-wrap"><table className="purchase-table"><thead><tr><th>Purchase No.</th><th>Supplier</th><th>Date</th><th>Amount</th><th>Status</th><th>Details</th></tr></thead><tbody>{pageBills.map(row => <tr key={row.id}><th scope="row">{row.bill_number || `P-${row.id}`}</th><td>{suppliers.find(supplier => String(supplier.id) === String(row.supplier_id))?.name ?? 'Supplier'}</td><td>{row.bill_date}</td><td>₹{row.grand_total.toLocaleString('en-IN')}</td><td><span className="status-chip">{row.status}</span></td><td><button className="small-action" onClick={() => void open(row.id)}>View bill</button></td></tr>)}</tbody></table></div>}
    <Pagination total={filteredBills.length} page={currentPage} pageSize={pageSize} onPageChange={setPage} />
  </section>
}

function PaymentsCredit() {
  const [kind, setKind] = useState<'customer' | 'supplier'>('customer')
  const [customers, setCustomers] = useState<Awaited<ReturnType<typeof getCustomers>>>([])
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([])
  const [partyId, setPartyId] = useState('')
  const [payments, setPayments] = useState<Payment[]>([])
  const [credit, setCredit] = useState<CreditOutstanding | null>(null)
  const [payables, setPayables] = useState<SupplierOutstanding | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [creditType, setCreditType] = useState<'none' | 'weekly' | 'monthly'>('none')
  const [creditLimit, setCreditLimit] = useState('0')
  const parties = kind === 'customer' ? customers : suppliers

  async function refresh() {
    setBusy(true); setError('')
    try {
      const rows = await getPayments(kind, partyId || undefined)
      setPayments(rows)
      if (kind === 'customer' && partyId) {
        const summary = await getCustomerCredit(partyId)
        setCredit(summary)
        setPayables(null)
        setCreditType(summary.policy?.policy_type ?? 'none')
        setCreditLimit(String(summary.policy?.limit_amount ?? 0))
      } else if (kind === 'supplier' && partyId) {
        setCredit(null)
        setPayables(await getSupplierOutstanding(partyId))
      } else { setCredit(null); setPayables(null) }
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load payments and credit.') }
    finally { setBusy(false) }
  }

  useEffect(() => { void Promise.all([getCustomers(), getSuppliers()]).then(([c, s]) => { setCustomers(c); setSuppliers(s) }).catch(e => setError(e instanceof Error ? e.message : 'Could not load contacts.')) }, [])
  useEffect(() => { void refresh() }, [kind, partyId])

  async function savePayment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!partyId) { setError('Choose a customer or supplier first.'); return }
    const data = new FormData(event.currentTarget)
    const amount = Number(data.get('amount'))
    if (!Number.isFinite(amount) || amount <= 0) { setError('Enter a payment amount greater than zero.'); return }
    if (!window.confirm('Record this payment?')) return
    setBusy(true); setError(''); setNotice('')
    const formElement = event.currentTarget
    try {
      const paidAt = new Date(String(data.get('paid_at')))
      if (Number.isNaN(paidAt.getTime())) throw new Error('Enter a valid payment date and time.')
      await recordPayment({ counterparty_type: kind, customer_id: kind === 'customer' ? partyId : undefined,
        supplier_id: kind === 'supplier' ? partyId : undefined, direction: kind === 'customer' ? 'in' : 'out',
        amount, method: String(data.get('method')), paid_at: paidAt.toISOString(),
        reference: String(data.get('reference') || '') || undefined }, crypto.randomUUID())
      setNotice('Payment recorded. Allocate it to posted bills to update outstanding balances.')
      formElement.reset()
      await refresh()
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not record payment.') }
    finally { setBusy(false) }
  }

  async function allocate(payment: Payment, billId: RecordId, amount: number) {
    if (!window.confirm('Allocate this payment to the selected bill?')) return
    setBusy(true); setError(''); setNotice('')
    try {
      await allocatePayment(payment.id, [{ bill_id: billId, amount }], crypto.randomUUID())
      setNotice('Payment allocated.')
      await refresh()
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not allocate payment.') }
    finally { setBusy(false) }
  }

  async function savePolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!partyId || kind !== 'customer') return
    const limit = Number(creditLimit)
    if (!Number.isFinite(limit) || limit < 0) { setError('Enter a valid nonnegative credit limit.'); return }
    if (!window.confirm('Save this customer credit policy?')) return
    setBusy(true); setError(''); setNotice('')
    try {
      await setCustomerCreditPolicy(partyId, { policy_type: creditType, limit_amount: limit, period_timezone: 'Asia/Kolkata' }, crypto.randomUUID())
      setNotice('Credit policy saved.')
      await refresh()
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not save credit policy.') }
    finally { setBusy(false) }
  }

  const localNow = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16) }
  return <section className="data-section"><div className="card-top"><h3>Payments and customer credit</h3><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div>
    <div className="section-tabs" aria-label="Payment counterparty"><button aria-pressed={kind === 'customer'} onClick={() => setKind('customer')}>Customer receipts</button><button aria-pressed={kind === 'supplier'} onClick={() => setKind('supplier')}>Supplier payments</button></div>
    <label className="field-label">{kind === 'customer' ? 'Customer' : 'Supplier'}<select value={partyId} onChange={e => setPartyId(e.target.value)}><option value="">Choose {kind}</option>{parties.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
    {error && <p className="error-card" role="alert">{error}</p>}{notice && <p className="success-card" role="status">{notice}</p>}
    {(credit || payables) && <><article className="stat-grid"><div className="stat-tile"><span>Invoiced</span><b>₹{(credit ?? payables)!.invoiced.toFixed(2)}</b></div><div className="stat-tile"><span>Paid</span><b>₹{(credit ?? payables)!.paid.toFixed(2)}</b></div><div className="stat-tile"><span>{kind === 'customer' ? 'Outstanding' : 'Payable'}</span><b>₹{(credit ?? payables)!.outstanding.toFixed(2)}</b></div></article>
      {kind === 'customer' && credit && <>
      <form className="receive-form" onSubmit={e => void savePolicy(e)}><h4>Credit policy</h4><label>Period<select value={creditType} onChange={e => setCreditType(e.target.value as typeof creditType)}><option value="none">No credit</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option></select></label><label>Limit (₹)<input type="number" min="0" step="0.01" value={creditLimit} onChange={e => setCreditLimit(e.target.value)}/></label><button className="primary-action" disabled={busy}>Save credit policy</button></form>
      <h4>Posted sales bills</h4></>}
      {kind === 'supplier' && <h4>Posted purchase bills</h4>}
      {(credit ?? payables)!.bills.some(b => b.outstanding > 0) ? <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Bill</th><th>Date</th><th>Total</th><th>Paid</th><th>Outstanding</th></tr></thead><tbody>{(credit ?? payables)!.bills.filter(b => b.outstanding > 0).map(bill => <tr key={bill.bill_id}><td>{bill.bill_number}</td><td>{new Date(bill.bill_date).toLocaleDateString('en-IN')}</td><td>₹{bill.total.toFixed(2)}</td><td>₹{bill.paid.toFixed(2)}</td><td><strong>₹{bill.outstanding.toFixed(2)}</strong></td></tr>)}</tbody></table></div> : <p className="empty-note">Nothing outstanding.</p>}
    </>}
    <form className="receive-form" onSubmit={e => void savePayment(e)}><h4>{kind === 'customer' ? 'Record customer payment' : 'Record supplier payment'}</h4><label>Amount (₹)<input name="amount" type="number" min="0.01" step="0.01" required/></label><label>Method<input name="method" required maxLength={40} placeholder="Cash, UPI, bank transfer"/></label><label>Paid at<input name="paid_at" type="datetime-local" required defaultValue={localNow()}/></label><label>Reference<input name="reference" maxLength={200}/></label><button className="primary-action" disabled={busy || !partyId}>Record payment</button></form>
    <h4>Recent payments</h4>{!busy && !payments.length && <p className="empty-note">No payments recorded for this contact.</p>}{payments.length > 0 && <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Date</th><th>{kind === 'customer' ? 'Received' : 'Paid'}</th><th>Method</th><th>Reference</th><th>Allocated</th><th>Unallocated</th><th>Action</th></tr></thead><tbody>{payments.map(payment => {
      const availableBills = (credit ?? payables)?.bills.filter(b => b.outstanding > 0) ?? []
      const bill = availableBills[0]
      const available = Math.max(0, payment.amount - payment.allocated_amount)
      return <tr key={payment.id}><td>{new Date(payment.paid_at).toLocaleString('en-IN')}</td><td><strong>₹{payment.amount.toFixed(2)}</strong></td><td>{payment.method}</td><td>{payment.reference || '—'}</td><td>₹{payment.allocated_amount.toFixed(2)}</td><td>₹{payment.unallocated_amount.toFixed(2)}</td><td>{bill && available > 0 ? <button className="small-action" disabled={busy} onClick={() => void allocate(payment, bill.bill_id, Math.min(available, bill.outstanding))}>Allocate to {bill.bill_number}</button> : '—'}</td></tr>
    })}</tbody></table></div>}
  </section>
}

function DataTools() {
  const [module, setModule] = useState<'products' | 'customers' | 'suppliers'>('products'); const [file, setFile] = useState<File | null>(null); const [preview, setPreview] = useState<ImportPreview | null>(null); const [error, setError] = useState(''); const [busy, setBusy] = useState(false); const [message, setMessage] = useState('')
  async function inspect() { if (!file) { setError('Choose a CSV or XLSX file.'); return } setBusy(true); setError(''); setMessage(''); try { setPreview(await previewImport(module, file)) } catch (e) { setError(e instanceof Error ? e.message : 'Could not preview import.') } finally { setBusy(false) } }
  async function commit() { if (!preview || preview.status !== 'ready') return; setBusy(true); setError(''); try { const result = await commitImport(preview.id); setMessage(`${result.counts.committed ?? 0} records imported successfully.`); setPreview(null); setFile(null) } catch (e) { setError(e instanceof Error ? e.message : 'Could not commit import.') } finally { setBusy(false) } }
  async function exportFile(format: 'csv' | 'xlsx') { setBusy(true); setError(''); try { await downloadExport(module, format) } catch (e) { setError(e instanceof Error ? e.message : 'Could not export data.') } finally { setBusy(false) } }
  return <section className="data-section"><h3>Import or export records</h3><p className="settings-description">Imports are validated before changes are committed. Fix every invalid row before committing. Exports download the selected shop data.</p><label className="field-label">Data type<select value={module} onChange={e => { setModule(e.target.value as typeof module); setPreview(null); setFile(null) }}><option value="products">Products</option><option value="customers">Customers</option><option value="suppliers">Suppliers</option></select></label><div className="row-actions"><button className="small-action" disabled={busy} onClick={() => void exportFile('csv')}>Download CSV</button><button className="small-action" disabled={busy} onClick={() => void exportFile('xlsx')}>Download XLSX</button></div><label className="field-label">Import file<input type="file" accept=".csv,.xlsx,.xlsm" onChange={e => { setFile(e.target.files?.[0] ?? null); setPreview(null) }}/></label><button className="primary-action" disabled={busy || !file} onClick={() => void inspect()}>{busy ? 'Working…' : 'Preview import'}</button>{error && <p className="error-card" role="alert">{error}</p>}{message && <p className="success-card" role="status">{message}</p>}{preview && <article className="data-card"><div className="card-top"><strong>Import preview · {preview.status}</strong><span>{preview.counts.valid} valid · {preview.counts.invalid} invalid</span></div>{preview.rows.slice(0, 20).map(row => <p key={row.row_number}>Row {row.row_number}: {String(row.data.name ?? '')} · {row.status}{row.errors.length ? ` · ${row.errors.join('; ')}` : ''}</p>)}{preview.rows.length > 20 && <p>Showing first 20 of {preview.rows.length} rows.</p>}<button className="primary-action" disabled={busy || preview.status !== 'ready'} onClick={() => void commit()}>Commit valid import</button></article>}</section>
}

function Reminders() {
  const [rows, setRows] = useState<Reminder[]>([])
  const [status, setStatus] = useState<'active' | 'due' | 'upcoming' | 'completed' | 'cancelled' | 'all'>('active')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState<{ id: RecordId; reason: string; dueAt: string } | null>(null)
  const [history, setHistory] = useState<{ id: RecordId; rows: ReminderHistory[] } | null>(null)

  async function refresh() {
    setBusy(true); setError('')
    try { setRows(await getReminders(status)) }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load reminders.') }
    finally { setBusy(false) }
  }
  useEffect(() => { void refresh() }, [status])

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const reason = String(form.get('reason') || '').trim()
    const dueAt = new Date(String(form.get('due_at') || ''))
    if (!reason || Number.isNaN(dueAt.getTime())) { setError('Enter a reminder and a valid due time.'); return }
    setBusy(true); setError('')
    try { await createReminder({ reason, due_at: dueAt.toISOString() }); formElement.reset(); await refresh() }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not create reminder.') }
    finally { setBusy(false) }
  }

  async function change(action: 'complete' | 'cancel' | 'snooze', id: RecordId) {
    setBusy(true); setError('')
    try {
      if (action === 'complete') await completeReminder(id)
      else if (action === 'cancel') await cancelReminder(id)
      else await snoozeReminder(id, new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString())
      await refresh()
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not update reminder.') }
    finally { setBusy(false) }
  }

  async function saveEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!editing) return
    const form = new FormData(event.currentTarget)
    const dueAt = new Date(String(form.get('due_at') || ''))
    const reason = String(form.get('reason') || '').trim()
    if (!reason || Number.isNaN(dueAt.getTime())) { setError('Enter a reminder and a valid due time.'); return }
    setBusy(true); setError('')
    try { await updateReminder(editing.id, { reason, due_at: dueAt.toISOString() }); setEditing(null); await refresh() }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not update reminder.') }
    finally { setBusy(false) }
  }

  async function showHistory(id: RecordId) {
    if (history?.id === id) { setHistory(null); return }
    setError('')
    try { setHistory({ id, rows: await getReminderHistory(id) }) }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load reminder history.') }
  }

  return <section className="data-section">
    <div className="card-top"><h3>Reminders and follow-ups</h3><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div>
    <p className="settings-description">Create a dated follow-up. Reminders notify you; they never place orders or change stock automatically.</p>
    <form className="receive-form" onSubmit={event => void add(event)}>
      <label>Reminder<input name="reason" required maxLength={500} placeholder="e.g. Call Ravi about the delivery" /></label>
      <label>Due date and time<input name="due_at" type="datetime-local" required defaultValue={localDateTime(new Date(Date.now() + 24 * 60 * 60 * 1000))} /></label>
      <button className="primary-action" disabled={busy}>Add reminder</button>
    </form>
    {error && <p className="error-card" role="alert">{error}</p>}
    <label className="field-label">Show reminders<select value={status} onChange={event => setStatus(event.target.value as typeof status)}><option value="active">Due and upcoming</option><option value="due">Due now</option><option value="upcoming">Upcoming</option><option value="completed">Completed</option><option value="cancelled">Cancelled</option><option value="all">All</option></select></label>
    {!busy && rows.length === 0 && <p className="empty-card">No reminders in this view.</p>}
    {rows.length > 0 && <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Reminder</th><th>Due</th><th>Status</th><th>Actions</th></tr></thead><tbody>{rows.map(reminder => <Fragment key={reminder.id}><tr>
      <td><strong>{reminder.reason}</strong>{reminder.linked_entity_type && <small>Linked {reminder.linked_entity_type}</small>}</td>
      <td>{new Date(reminder.snoozed_until ?? reminder.due_at).toLocaleString('en-IN')}</td>
      <td><span className={`status-chip ${reminder.status}`}>{reminder.is_due ? 'Due' : reminder.status}</span></td>
      <td><div className="row-actions">
        {(reminder.status === 'pending' || reminder.status === 'snoozed') && <><button disabled={busy} onClick={() => setEditing({ id: reminder.id, reason: reminder.reason, dueAt: localDateTime(new Date(reminder.due_at)) })}>Edit</button><button disabled={busy} onClick={() => void change('snooze', reminder.id)}>Snooze 1 day</button><button className="primary-action" disabled={busy} onClick={() => void change('complete', reminder.id)}>Complete</button><button className="secondary" disabled={busy} onClick={() => void change('cancel', reminder.id)}>Cancel reminder</button></>}
        <button className="secondary" onClick={() => void showHistory(reminder.id)}>History</button>
      </div></td></tr>
      {editing?.id === reminder.id && <tr><td colSpan={4}><form className="receive-form" onSubmit={event => void saveEdit(event)}><label>Reminder<input name="reason" required maxLength={500} defaultValue={editing.reason}/></label><label>Due date and time<input name="due_at" type="datetime-local" required defaultValue={editing.dueAt}/></label><div className="row-actions"><button className="primary-action" disabled={busy}>Save changes</button><button type="button" className="secondary" onClick={() => setEditing(null)}>Cancel edit</button></div></form></td></tr>}
      {history?.id === reminder.id && <tr><td colSpan={4}><strong>Reminder history</strong>{history.rows.map(row => <p key={row.id}>{row.action} · {new Date(row.created_at).toLocaleString('en-IN')}</p>)}</td></tr>}
    </Fragment>)}</tbody></table></div>}
  </section>
}

function localDateTime(date: Date) {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}

function AuditLogs() {
  const [rows, setRows] = useState<AuditEvent[]>([])
  const [query, setQuery] = useState('')
  const [eventType, setEventType] = useState('')
  const [appliedQuery, setAppliedQuery] = useState('')
  const [appliedType, setAppliedType] = useState('')
  const [offset, setOffset] = useState(0)
  const [total, setTotal] = useState(0)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  async function refresh(q = appliedQuery, type = appliedType, page = offset) {
    setBusy(true); setError('')
    try { const result = await getAuditEvents(q, type, 50, page); setRows(result.items); setTotal(result.total) }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load activity logs.') }
    finally { setBusy(false) }
  }
  useEffect(() => { void refresh() }, [appliedQuery, appliedType, offset])

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setOffset(0); setAppliedQuery(query); setAppliedType(eventType)
  }

  return <section className="data-section">
    <div className="card-top"><h3>Business activity log</h3><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div>
    <p className="settings-description">Read-only history of recorded shop changes.</p>
    <form className="stock-search" onSubmit={search}><input value={query} onChange={event => setQuery(event.target.value)} aria-label="Search activity" placeholder="Search event, record or description"/><input value={eventType} onChange={event => setEventType(event.target.value)} aria-label="Filter by event type" placeholder="Event type (optional)"/><button disabled={busy}>Search</button></form>
    {error && <p className="error-card" role="alert">{error}</p>}
    {!busy && rows.length === 0 && <p className="empty-card">No activity matched this search.</p>}
    {rows.length > 0 && <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Time</th><th>Activity</th><th>Event</th><th>Record</th></tr></thead><tbody>{rows.map(row => <tr key={row.id}><td>{new Date(row.created_at).toLocaleString('en-IN')}</td><td><strong>{row.description || row.event_type}</strong>{(row.before_state || row.after_state || Object.keys(row.metadata).length > 0) && <details><summary>Change details</summary><pre>{JSON.stringify({ before: row.before_state, after: row.after_state, metadata: row.metadata }, null, 2)}</pre></details>}</td><td>{row.event_type}</td><td>{row.entity_type}<small>{row.entity_id}</small></td></tr>)}</tbody></table></div>}
    <div className="row-actions"><button className="secondary" disabled={busy || offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>Previous</button><span>{total ? `${offset + 1}–${Math.min(offset + rows.length, total)} of ${total}` : '0 results'}</span><button className="secondary" disabled={busy || offset + rows.length >= total} onClick={() => setOffset(offset + 50)}>Next</button></div>
  </section>
}

function ProductInformationView() {
  const [products, setProducts] = useState<CatalogueProduct[]>([])
  const [selected, setSelected] = useState('')
  const [info, setInfo] = useState<ProductInformation | null>(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    getCatalogue('', 'all').then(rows => { if (active) { setProducts(rows); if (rows[0]) setSelected(String(rows[0].id)) } })
      .catch(e => { if (active) setError(e instanceof Error ? e.message : 'Could not load products.') })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [])
  useEffect(() => {
    let active = true
    if (!selected) { setInfo(null); return }
    setBusy(true); setError('')
    getProductInformation(selected).then(result => { if (active) setInfo(result) })
      .catch(e => { if (active) setError(e instanceof Error ? e.message : 'Could not load product information.') })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [selected])

  return <section className="data-section"><div className="card-top"><h3>Product information</h3></div>
    <label className="field-label">Product<select aria-label="Product" value={selected} onChange={event => setSelected(event.target.value)}><option value="">Choose a product</option>{products.map(product => <option key={product.id} value={product.id}>{product.name}{product.product_code ? ` · ${product.product_code}` : ''}</option>)}</select></label>
    {busy && <p className="status-card">Loading product information…</p>}{error && <p role="alert" className="error-card">{error}</p>}
    {!busy && !selected && <p className="empty-card">No catalogue products found.</p>}
    {info && <>
      <div className="stat-grid">
        <div className="stat-tile"><span>Total stock</span><b>{info.locations.reduce((sum, l) => sum + l.quantity, 0)} {info.base_unit}</b></div>
        <div className="stat-tile"><span>Selling price</span><b>{info.current_selling_price == null ? 'Unknown' : `₹${info.current_selling_price}`}</b></div>
        <div className="stat-tile"><span>Sold, last {info.sales.period_days} days</span><b>{info.sales.units_sold} {info.base_unit}</b><small>₹{info.sales.revenue} revenue</small></div>
        <div className="stat-tile"><span>Stock value (known cost)</span><b>₹{info.stock_investment.known_cost_inr}</b><small>{info.stock_investment.unknown_cost_quantity} units with unknown cost</small></div>
      </div>
      <article className="data-card"><strong>Sales by day, last {info.sales.period_days} days</strong>{info.sales.units_sold === 0 ? <p className="empty-note">No completed sales of this product in this period.</p> : (() => { const max = Math.max(1, ...info.sales_by_day.map(day => day.units)); return <div className="business-sales-chart" role="img" aria-label={`Units sold per day for ${info.name}`}>{info.sales_by_day.map(day => <div className="business-sales-day" key={day.date} title={`${day.date}: ${day.units} ${info.base_unit} · ₹${day.revenue_inr}`}><span style={{ height: `${Math.max(day.units ? 8 : 1, day.units / max * 100)}%` }} /><small>{new Date(`${day.date}T00:00:00`).getDate()}</small></div>)}</div> })()}
        <p>{info.sales.velocity_per_day.toFixed(2)} units/day · {info.sales.days_of_stock == null ? 'stock cover unavailable' : `${info.sales.days_of_stock.toFixed(1)} days of stock at this rate`} · gross profit on known-cost units ₹{info.sales.gross_profit_on_known_cost.toFixed(2)} (not net profit)</p></article>
      <article className="data-card"><strong>Stock by location</strong><BarList label={`Stock by location for ${info.name}`} rows={info.locations.map(location => ({ name: location.name, value: location.quantity, display: `${location.quantity} ${info.base_unit}` }))} /></article>
      <article className="data-card"><strong>Product details</strong><p>{[info.category_name || 'Uncategorised', info.brand, info.manufacturer_name, info.product_code, info.size_value && info.size_unit ? `${info.size_value} ${info.size_unit}` : null, info.base_unit].filter(Boolean).join(' · ')}</p><p>Aliases: {info.aliases.length ? info.aliases.map(alias => alias.alias).join(', ') : 'None'} · Reorder level: {info.reorder_level} {info.base_unit}</p></article>
      <h4>Stock batches</h4>{!info.batches.length ? <p className="empty-note">No batch history.</p> : <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Location</th><th>Remaining</th><th>Received</th><th>Supplier</th><th>Unit cost</th><th>Expiry</th></tr></thead><tbody>{info.batches.map(batch => <tr key={batch.id}><td>{batch.location}</td><td>{batch.remaining_quantity} {batch.unit}</td><td>{new Date(batch.received_at).toLocaleDateString('en-IN')}</td><td>{batch.supplier || 'Unknown'}</td><td>{batch.unit_cost_snapshot == null ? 'Unknown' : `₹${batch.unit_cost_snapshot}`}</td><td>{batch.expiry_date || '—'}</td></tr>)}</tbody></table></div>}
      <h4>Recent posted purchases</h4>{!info.purchase_history.length ? <p className="empty-note">No posted purchases.</p> : <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Date</th><th>Supplier</th><th>Bill</th><th>Received</th><th>Unit cost</th></tr></thead><tbody>{info.purchase_history.slice(0, 10).map((purchase, index) => <tr key={`${purchase.bill_id}-${index}`}><td>{purchase.bill_date}</td><td>{purchase.supplier}</td><td>{purchase.bill_number || '—'}</td><td>{purchase.received_quantity}/{purchase.quantity} {purchase.unit}</td><td>₹{purchase.unit_cost}</td></tr>)}</tbody></table></div>}
      <h4>Recent selling-price changes</h4>{!info.price_history.length ? <p className="empty-note">No price history.</p> : <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Date</th><th>Old price</th><th>New price</th><th>Source</th></tr></thead><tbody>{info.price_history.slice(0, 10).map((price, index) => <tr key={`${price.effective_at}-${index}`}><td>{new Date(price.effective_at).toLocaleDateString('en-IN')}</td><td>{price.old_price == null ? 'Initial' : `₹${price.old_price}`}</td><td>₹{price.new_price}</td><td>{price.source || 'Unknown'}</td></tr>)}</tbody></table></div>}
    </>}
  </section>
}
