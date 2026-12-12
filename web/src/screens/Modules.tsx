import { Component, Fragment, useEffect, useRef, useState, type ErrorInfo, type FormEvent, type ReactNode } from 'react'
import { allocatePayment, cancelPurchase, changeSellingPrice, commitImport, createCategory, createCatalogueProduct, createPurchase, downloadExport, getBalances, getBillPayments, getCatalogue, getCategories, getCustomerCredit, getCustomers, getPayments, getPurchase, getPurchaseBillPayments, getPurchases, getSupplierOutstanding, getSuppliers, getItems, getPriceHistory, postPurchase, previewImport, recordPayment, setCustomerCreditPolicy, updateCatalogueProduct, type Balances, type BillPayment, type CatalogueProduct, type Category, type CreditOutstanding, type ImportPreview, type Payment, type PurchaseBill, type RecordId, type StockItem, type SupplierOutstanding, type SupplierProfile } from '../api'
import { cancelReminder, completeReminder, createReminder, getReminderHistory, getReminders, snoozeReminder, updateReminder, type Reminder, type ReminderHistory } from '../api'
import { getAuditEvents, receiveStock, type AuditEvent } from '../api'
import Pagination from '../components/Pagination'
import ProductInfo from './ProductInfo'
import DataButtons from '../components/DataButtons'
import Balance from '../components/BalanceTiles'
import { useDialogs } from '../components/DialogProvider'
import { Icon, money } from '../components/ui'

export type ModuleArea = 'catalogue' | 'product-info' | 'purchases' | 'payments' | 'data' | 'reminders' | 'logs'
const areaTitles: Record<ModuleArea, string> = { catalogue: 'Catalogue', 'product-info': 'Product information', purchases: 'Purchases', payments: 'Credit & payments', data: 'Import & export', reminders: 'Reminders', logs: 'Audit logs' }
export default function Modules({ initialArea = 'catalogue', standalone = false, initialProductId = null, initialCreditTarget = null, onNavigate }: { initialArea?: ModuleArea; standalone?: boolean; initialProductId?: RecordId | null; initialCreditTarget?: { kind: 'customer' | 'supplier'; id?: RecordId } | null; onNavigate?: (page: 'Customers' | 'Suppliers' | 'Product information' | 'Purchases') => void }) {
  const [area, setArea] = useState<ModuleArea>(initialArea)
  return <section className="data-screen">{standalone ? <div className="screen-heading"><div><span className="eyebrow">SHOP OPERATIONS</span><h2>{areaTitles[area]}</h2></div></div> : <div className="screen-heading"><div><span className="eyebrow">CATALOGUE · PURCHASING · DATA</span><h2>Shop operations</h2></div></div>}
    {!standalone && <div className="section-tabs" aria-label="Shop operations"><button aria-pressed={area === 'catalogue'} onClick={() => setArea('catalogue')}>Catalogue</button><button aria-pressed={area === 'product-info'} onClick={() => setArea('product-info')}>Product information</button><button aria-pressed={area === 'purchases'} onClick={() => setArea('purchases')}>Purchases</button><button aria-pressed={area === 'payments'} onClick={() => setArea('payments')}>Credit &amp; payments</button><button aria-pressed={area === 'data'} onClick={() => setArea('data')}>Import &amp; export</button><button aria-pressed={area === 'reminders'} onClick={() => setArea('reminders')}>Reminders</button><button aria-pressed={area === 'logs'} onClick={() => setArea('logs')}>Logs</button></div>}
    {area === 'catalogue' ? <Catalogue /> : area === 'product-info' ? <ProductInfo /> : area === 'purchases' ? <PurchaseScreenBoundary><Purchases initialProductId={initialProductId} /></PurchaseScreenBoundary> : area === 'payments' ? <PaymentsCredit initialTarget={initialCreditTarget} /> : area === 'data' ? <DataTools /> : area === 'reminders' ? <Reminders onNavigate={onNavigate} /> : <AuditLogs />}
  </section>
}

function Catalogue() {
  const { prompt, notify } = useDialogs()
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
    try { const created = await createCatalogueProduct({ name, base_unit: String(form.get('unit') || 'pcs'), brand: String(form.get('brand') || '') || null, product_code: String(form.get('code') || '') || null, size_value: form.get('size') ? Number(form.get('size')) : null, size_unit: String(form.get('sizeUnit') || '') || null, reorder_level: Number(form.get('reorder') || 0), current_selling_price: price ? Number(price) : null, tax_rate: form.get('gst') ? Number(form.get('gst')) : null, aliases: String(form.get('aliases') || '').split(',').map(x => x.trim()).filter(Boolean), category_id: String(form.get('category') || '') || null }); const openingQty = Number(form.get('openingQty') || 0); if (openingQty > 0) await receiveStock(created.id, openingQty, 'godown', crypto.randomUUID(), { unit_cost: form.get('openingCost') ? Number(form.get('openingCost')) : null, expiry_date: String(form.get('openingExpiry') || '') || null }); formElement.reset(); setAdding(false); await refresh() }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not add this product.') } finally { setBusy(false) }
  }
  async function editPrice(product: CatalogueProduct) {
    const answer = await prompt({ title: `Change selling price · ${product.name}`, label: 'New selling price (₹)', initialValue: String(product.current_selling_price ?? ''), confirmLabel: 'Update price', validate: value => value.trim() && Number.isFinite(Number(value)) && Number(value) >= 0 ? null : 'Enter a valid nonnegative price.' })
    if (answer === null) return
    setBusy(true); setError('')
    try { await changeSellingPrice(product.id, Number(answer)); await refresh(); notify('Selling price updated.') }
    catch (e) { const message = e instanceof Error ? e.message : 'Could not update price.'; setError(message); notify(message, 'error') }
    finally { setBusy(false) }
  }
  async function showHistory(id: RecordId) { if (String(selected) === String(id)) { setSelected(null); return } setSelected(id); try { setHistory(await getPriceHistory(id)) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load price history.') } }
  async function addCategory() {
    const name = await prompt({ title: 'Add category', label: 'Category name', confirmLabel: 'Add category', validate: value => value.trim() ? null : 'Enter a category name.' })
    if (name === null) return
    setError('')
    try { await createCategory(name.trim()); await refresh(); notify('Category added.') }
    catch (e) { const message = e instanceof Error ? e.message : 'Could not add category.'; setError(message); notify(message, 'error') }
  }
  const pageSize = 10
  const currentPage = Math.min(page, Math.max(1, Math.ceil(products.length / pageSize)))
  const pageProducts = products.slice((currentPage - 1) * pageSize, currentPage * pageSize)
  return <>
    <section className="data-section"><div className="card-top"><h3>Product catalogue</h3><div className="row-actions catalogue-header-actions"><button type="button" className="refresh catalogue-header-button" disabled={busy} onClick={() => void refresh()}>Refresh</button><button type="button" className="small-action catalogue-header-button" onClick={() => void addCategory()}>Add category</button><button type="button" className="primary-action catalogue-header-button" onClick={() => setAdding(value => !value)}>{adding ? 'Close form' : 'Add product'}</button></div></div>
      <DataButtons exports={[{ module: 'products', label: 'products' }]} importModule="products" onImported={() => void refresh()} />
      <form className="stock-search" onSubmit={e => { e.preventDefault(); void refresh() }}><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search name or product code" aria-label="Search catalogue"/><button disabled={busy}>Search</button></form>
      {error && <p className="error-card" role="alert">{error}</p>}
      {adding && <form className="receive-form" onSubmit={e => void addProduct(e)}><label>Product name<input name="name" required/></label><label>Category<select name="category"><option value="">No category</option>{categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label><label>Brand<input name="brand"/></label><label>Product code<input name="code"/></label><label>Size value<input name="size" type="number" min="0.001" step="any"/></label><label>Size unit<input name="sizeUnit" placeholder="inch, mm, litre"/></label><label>Base unit<input name="unit" defaultValue="pcs" required/></label><label>Selling price (₹)<input name="price" type="number" min="0" step="0.01"/></label><label>Reorder level<input name="reorder" type="number" min="0" step="any" defaultValue="0"/></label><label>GST (%)<input name="gst" type="number" min="0" max="100" step="0.01" defaultValue=""/></label><label>Opening stock (optional)<input name="openingQty" type="number" min="0" step="any"/></label><label>Opening unit cost (₹)<input name="openingCost" type="number" min="0" step="0.01"/></label><label>Opening expiry date (optional)<input name="openingExpiry" type="date"/></label><label>Aliases<input name="aliases" placeholder="Comma separated"/></label><button className="primary-action" disabled={busy}>Add product to catalogue</button></form>}
      {!busy && products.length === 0 && <p className="empty-card">No catalogue products found.</p>}
      {products.length > 0 && <div className="catalogue-table-wrap"><table className="catalogue-table"><thead><tr><th>Product name</th><th>Category</th><th>Unit</th><th>Selling price</th><th>GST</th><th>Reorder level</th><th>Status</th><th>Actions</th></tr></thead><tbody>{pageProducts.map(product => <Fragment key={product.id}><tr><th scope="row">{product.name}{product.product_code ? <small>{product.product_code}</small> : null}</th><td>{categories.find(category => String(category.id) === String(product.category_id))?.name ?? '—'}</td><td>{product.base_unit}</td><td>{product.current_selling_price == null ? 'Unknown' : `${money(Number(product.current_selling_price))}`}</td><td>{product.tax_rate == null ? '—' : `${product.tax_rate}%`}</td><td>{product.reorder_level}</td><td><span className="status-chip">{product.status}</span></td><td><div className="directory-actions"><button className="small-action" onClick={() => void editPrice(product)}>Price</button><button className="small-action" onClick={() => void showHistory(product.id)}>History</button><button className="small-action" onClick={async () => { const status = product.status === 'active' ? 'inactive' : 'active'; try { await updateCatalogueProduct(product.id, { status }); await refresh() } catch (e) { setError(e instanceof Error ? e.message : 'Could not update product status.') } }}>{product.status === 'active' ? 'Deactivate' : 'Activate'}</button></div></td></tr>{String(selected) === String(product.id) && <tr><td colSpan={8}><strong>Selling price history</strong>{history.map((row, i) => <p key={`${row.effective_at}-${i}`}>{row.old_price == null ? 'Initial' : `${money(Number(row.old_price))}`} → {money(Number(row.new_price))} · {row.source} · {new Date(row.effective_at).toLocaleString('en-IN')}</p>)}{!history.length && <p>No price changes recorded.</p>}</td></tr>}</Fragment>)}</tbody></table></div>}
      <Pagination total={products.length} page={currentPage} pageSize={pageSize} onPageChange={setPage} />
    </section>
  </>
}

class PurchaseScreenBoundary extends Component<{ children: ReactNode }, { hasError: boolean }> {
  state = { hasError: false }

  static getDerivedStateFromError() {
    return { hasError: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Purchase screen render failed:', error, info.componentStack)
  }

  render() {
    if (this.state.hasError) {
      return <div className="error-card" role="alert">
        <strong>Purchase screen could not be displayed.</strong>
        <p>Your saved purchase data has not been deleted. Reload the screen to fetch the latest bill status.</p>
        <button className="refresh" onClick={() => window.location.reload()}>Reload Munshi</button>
      </div>
    }
    return this.props.children
  }
}

function Purchases({ initialProductId }: { initialProductId?: RecordId | null }) {
  const { confirm, notify } = useDialogs()
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([])
  const [products, setProducts] = useState<StockItem[]>([])
  const [bills, setBills] = useState<PurchaseBill[]>([])
  const [bill, setBill] = useState<PurchaseBill | null>(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)
  const [creating, setCreating] = useState(initialProductId != null)
  const [whatsappOpened, setWhatsappOpened] = useState(false)
  const [purchasePayments, setPurchasePayments] = useState<BillPayment[]>([])
  const [purchasePaymentMethod, setPurchasePaymentMethod] = useState('Cash')
  const [filter, setFilter] = useState<'all' | PurchaseBill['status']>('all')
  const [page, setPage] = useState(1)
  const selectedProductId = initialProductId == null ? '' : String(initialProductId)
  const [purchaseLineCount, setPurchaseLineCount] = useState(1)

  async function refresh() {
    setBusy(true)
    setError('')
    try {
      const [supplierRows, productRows, purchaseRows] = await Promise.all([getSuppliers(), getItems(), getPurchases()])
      setSuppliers(supplierRows)
      setProducts(productRows)
      setBills(purchaseRows)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load purchases.')
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => { void refresh() }, [])

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const productIds = form.getAll('product').map(String)
    const quantities = form.getAll('qty').map(Number)
    const costs = form.getAll('cost').map(Number)
    const discounts = form.getAll('discount').map(Number)
    const taxes = form.getAll('tax').map(Number)
    const taxModes = form.getAll('taxMode').map(String)
    const lines = productIds.map((id, i) => {
      const product = products.find(p => String(p.id) === id)
      return product ? { product_id: product.id, quantity: quantities[i], unit: product.unit, unit_cost: costs[i], discount: discounts[i] || 0, ...(taxModes[i] === 'amount' ? { tax: taxes[i] || 0 } : { tax_percent: taxes[i] || 0 }) } : null
    })
    if (lines.some(line => !line) || lines.length === 0) { setError('Choose a product for every purchase line.'); return }
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const saved = await createPurchase({
        supplier_id: String(form.get('supplier')),
        bill_number: String(form.get('number') || '') || undefined,
        bill_date: String(form.get('date')),
        due_date: String(form.get('due') || '') || null,
        payment_terms_snapshot: String(form.get('terms')) as 'cash' | 'credit',
        lines: lines as NonNullable<typeof lines[number]>[],
      })
      const safeSaved = { ...saved, lines: Array.isArray(saved.lines) ? saved.lines : [] }
      setBill(safeSaved)
      setCreating(false)
      setBills(current => [safeSaved, ...current.filter(row => String(row.id) !== String(safeSaved.id))])
      setSuccess('Purchase draft saved.')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save purchase draft.')
    } finally {
      setBusy(false)
    }
  }

  async function open(id: RecordId) {
    setError('')
    setSuccess('')
    setCreating(false)
    setWhatsappOpened(false)
    try {
      const selectedBill = await getPurchase(id)
      setBill({ ...selectedBill, lines: Array.isArray(selectedBill.lines) ? selectedBill.lines : [] })
      setPurchasePayments(await getPurchaseBillPayments(selectedBill.id))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load purchase bill.')
    }
  }

  async function post() {
    if (!bill || busy || bill.status !== 'draft') return
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const posted = await postPurchase(bill.id, bill.payment_terms_snapshot === 'cash' ? purchasePaymentMethod : undefined)
      // Keep the already-loaded lines if the post response omits them. Do not
      // replace the open bill with an incomplete response or trigger a second
      // full-screen refresh after the stock receipt succeeds.
      const postedBill: PurchaseBill = {
        ...bill,
        ...posted,
        status: 'posted',
        lines: Array.isArray(posted.lines) && posted.lines.length ? posted.lines : bill.lines,
      }
      setBill(postedBill)
      setPurchasePayments(await getPurchaseBillPayments(postedBill.id))
      setBills(current => current.map(row => String(row.id) === String(postedBill.id) ? postedBill : row))
      setSuccess('Order confirmed. Record each physical delivery below to update stock and create its lot.')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not post purchase bill. Check the bill status before retrying.')
    } finally {
      setBusy(false)
    }
  }

  async function cancelDraft() {
    if (!bill || busy || bill.status !== 'draft') return
    const approved = await confirm({ title: 'Cancel this purchase draft?', message: 'This draft has not been posted, so cancelling it will not change stock or supplier balances.', confirmLabel: 'Cancel draft', destructive: true })
    if (!approved) return
    setBusy(true); setError('')
    try {
      const cancelled = await cancelPurchase(bill.id)
      const updated = { ...bill, ...cancelled, status: 'cancelled' as const }
      setBill(updated); setBills(current => current.map(row => String(row.id) === String(updated.id) ? updated : row))
      setSuccess('Purchase draft cancelled. Stock and supplier balances were unchanged.')
      notify('Purchase draft cancelled.')
    } catch (e) { const message = e instanceof Error ? e.message : 'Could not cancel this purchase draft.'; setError(message); notify(message, 'error') }
    finally { setBusy(false) }
  }

  const filteredBills = bills.filter(row => filter === 'all' || row.status === filter)
  const pageSize = 10
  const currentPage = Math.min(page, Math.max(1, Math.ceil(filteredBills.length / pageSize)))
  const pageBills = filteredBills.slice((currentPage - 1) * pageSize, currentPage * pageSize)
  const closeBill = () => { setBill(null); setCreating(false); setWhatsappOpened(false); setSuccess(''); setError('') }
  const receivedInFull = (purchase: PurchaseBill) => purchase.lines.length > 0 && purchase.lines.every(line => Number(line.received_quantity) >= Number(line.quantity))
  const selectedSupplier = bill ? suppliers.find(supplier => String(supplier.id) === String(bill.supplier_id)) : null
  const supplierOrderMessage = bill ? [
    `Hello ${selectedSupplier?.name || 'Supplier'},`,
    `Please confirm this order from our shop.`,
    ...bill.lines.map(line => `• ${line.product_name_snapshot || line.description_snapshot}: ${line.quantity} ${line.unit} @ ${money(Number(line.unit_cost))}`),
    `Total: ${money(Number(bill.grand_total))}`,
    bill.due_date ? `Expected delivery date: ${bill.due_date}` : '',
  ].filter(Boolean).join('\n') : ''
  const supplierWhatsApp = selectedSupplier?.whatsapp ? `https://wa.me/${selectedSupplier.whatsapp.replace(/\D/g, '')}?text=${encodeURIComponent(supplierOrderMessage)}` : null

  return <section className="data-section">
    <DataButtons exports={[{ module: 'purchases', label: 'purchases' }, { module: 'lots', label: 'lots' }]} />
    <div className="card-top">
      <div><h3>Purchase history</h3><p className="settings-description">Save a supplier order draft, send its WhatsApp message, confirm it here, then record each physical delivery into Godown.</p></div>
      <button className="primary-action" disabled={busy} onClick={() => { setBill(null); setWhatsappOpened(false); setCreating(value => !value); setError(''); setSuccess('') }}>{creating ? 'Close form' : 'New Purchase'}</button>
    </div>
    {error && <p className="error-card" role="alert">{error}</p>}
    {success && <p className="success-card" role="status">{success}</p>}

    {creating && !bill && <form className="receive-form" onSubmit={e => void save(e)}>
      <label>Supplier<select required name="supplier"><option value="">Choose supplier</option>{suppliers.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
      <label>Supplier bill number<input name="number"/></label>
      <label>Bill date<input required name="date" type="date" defaultValue={new Date().toISOString().slice(0,10)}/></label>
      <label>Due date<input name="due" type="date"/></label>
      <label>Payment terms<select name="terms" defaultValue="credit"><option value="credit">Credit (pay later)</option><option value="cash">Cash (pay in full when confirming)</option></select></label>
      <h4>Products in this supplier order</h4>{Array.from({ length: purchaseLineCount }, (_, i) => <div className="data-card" key={i}><strong>Product {i + 1}</strong><label>Product<select required name="product" defaultValue={i === 0 ? selectedProductId : ''}><option value="">Choose product</option>{products.map(p => <option key={p.id} value={p.id}>{p.label} · {p.brand || 'Brand not set'}</option>)}</select></label><label>Quantity<input required name="qty" type="number" min="0.001" step="any" defaultValue="1"/></label><label>Unit cost (₹)<input required name="cost" type="number" min="0" step="0.0001"/></label><label>Discount (₹)<input name="discount" type="number" min="0" step="0.01" defaultValue="0"/></label><label>Tax value<span className="inline-fields"><input name="tax" type="number" min="0" step="0.01" defaultValue="0"/><select name="taxMode" aria-label={`Tax unit for product ${i + 1}`} defaultValue="percent"><option value="percent">Rate (%)</option><option value="amount">Amount (₹)</option></select></span></label><button type="button" className="small-action" disabled={purchaseLineCount === 1} onClick={() => setPurchaseLineCount(n => n - 1)}>Remove product</button></div>)}<button type="button" className="small-action" onClick={() => setPurchaseLineCount(n => n + 1)}>＋ Add another product</button>
      <button className="primary-action" disabled={busy || !suppliers.length}>Save purchase draft</button>
    </form>}

    {bill && <article className="data-card purchase-bill-detail">
      <div className="card-top">
        <strong>Purchase bill {bill.bill_number || `#${bill.id}`}</strong>
        <div className="purchase-bill-heading-actions"><span className={`status-chip ${receivedInFull(bill) ? 'received' : bill.status}`}>{receivedInFull(bill) ? 'received' : bill.status === 'posted' ? 'confirmed' : bill.status}</span><button type="button" className="bill-close" aria-label="Close bill details" title="Close bill details" onClick={closeBill}>×</button></div>
      </div>
      <p>Bill date {bill.bill_date}{bill.due_date ? ` · Due ${bill.due_date}` : ''} · {bill.payment_terms_snapshot === 'cash' ? 'Cash' : 'Credit'}</p>
      {bill.status === 'draft' && <section className="data-card"><strong>Supplier order message</strong><p className="settings-description">Review this exact message. Send it in WhatsApp, return here, then confirm that you sent it.</p><pre className="whatsapp-message-preview">{supplierOrderMessage}</pre>{bill.payment_terms_snapshot === 'cash' && <label>Payment method<select value={purchasePaymentMethod} onChange={event => setPurchasePaymentMethod(event.target.value)}><option>Cash</option><option>UPI</option><option>Bank transfer</option><option>Card</option><option>Cheque</option></select></label>}{supplierWhatsApp ? <div className="row-actions"><a className="primary-action" href={supplierWhatsApp} target="_blank" rel="noreferrer" onClick={() => setWhatsappOpened(true)}>Send on WhatsApp</a><button type="button" className="small-action" disabled={busy || !whatsappOpened} onClick={() => void post()}>I sent it</button></div> : <p className="error-card">Add a WhatsApp number for this supplier before sending the order.</p>}</section>}
      {(Array.isArray(bill.lines) ? bill.lines : []).map(line => <div className="data-row" key={line.id}>
        <strong>{line.product_name_snapshot || line.description_snapshot}{line.brand_snapshot ? ` · ${line.brand_snapshot}` : ''}</strong>
        <span>{line.quantity} {line.unit} · received {line.received_quantity} {line.unit} · pending {Math.max(0, Number(line.quantity) - Number(line.received_quantity))} {line.unit} · {money(Number(line.unit_cost))} each</span>
        {bill.status === 'posted' && Number(line.quantity) > Number(line.received_quantity) && <PurchaseLineReceipt bill={bill} line={line} disabled={busy} onReceived={async () => { const updated = await getPurchase(bill.id); setBill({ ...updated, lines: Array.isArray(updated.lines) ? updated.lines : [] }); setBills(rows => rows.map(row => String(row.id) === String(updated.id) ? updated : row)); setSuccess('Physical receipt recorded. Inventory and lot history are updated.') }} />}
      </div>)}
      <p>Subtotal {money(Number(bill.subtotal))} · Discount {money(Number(bill.discount_total))} · Tax {money(Number(bill.tax_total))}</p>
      <strong>Grand total {money(Number(bill.grand_total))}</strong>
      {bill.status === 'posted' && <section className="data-card"><strong>Supplier payments</strong><p>Paid {money(Number(purchasePayments.reduce((sum, payment) => sum + Number(payment.allocated_amount), 0)))} · Outstanding {money(Math.max(0, Number(bill.grand_total) - purchasePayments.reduce((sum, payment) => sum + Number(payment.allocated_amount), 0)))}</p>{purchasePayments.length ? purchasePayments.map(payment => <div className="data-row" key={`${payment.id}-${payment.allocated_at}`}><span>{payment.paid_at.slice(0, 10)} · {payment.method}{payment.reference ? ` · ${payment.reference}` : ''}</span><strong>{money(Number(payment.allocated_amount))}</strong></div>) : <p className="settings-description">No payments allocated to this bill yet.</p>}</section>}
      <div className="row-actions">
        {bill.status === 'draft' && <><span className="settings-description">Save this bill as a draft, then send the WhatsApp message and confirm it above.</span><button type="button" className="secondary" disabled={busy} onClick={() => void cancelDraft()}>Cancel draft</button></>}
        {bill.status === 'posted' && <span className="settings-description">Posted bills cannot be cancelled here because receipts and supplier payments may already be linked. Corrections for posted bills are not supported yet.</span>}
        <button type="button" className="refresh" disabled={busy} onClick={closeBill}>Back to purchases</button>
      </div>
    </article>}

    <div className="purchase-tabs section-tabs" aria-label="Purchase status">{(['all', 'draft', 'posted', 'cancelled'] as const).map(status => <button key={status} aria-pressed={filter === status} onClick={() => { setFilter(status); setPage(1) }}>{status === 'all' ? 'All purchases' : status === 'posted' ? 'Confirmed / received' : status[0].toUpperCase() + status.slice(1)}{status === 'all' ? ` (${bills.length})` : ` (${bills.filter(row => row.status === status).length})`}</button>)}</div>
    {busy && !bills.length && <p className="empty-note">Loading purchases…</p>}
    {!busy && !filteredBills.length && <p className="empty-note">No {filter === 'all' ? '' : `${filter} `}purchase bills recorded.</p>}
    {filteredBills.length > 0 && <div className="purchase-table-wrap"><table className="purchase-table"><thead><tr><th>Purchase No.</th><th>Supplier</th><th>Date</th><th>Amount</th><th>Status</th><th>Details</th></tr></thead><tbody>{pageBills.map(row => <tr key={row.id}>
      <th scope="row">{row.bill_number || `P-${row.id}`}</th>
      <td>{suppliers.find(supplier => String(supplier.id) === String(row.supplier_id))?.name ?? 'Supplier'}</td>
      <td>{row.bill_date}</td>
      <td>{money(Number(row.grand_total ?? 0))}</td>
      <td><span className={`status-chip ${receivedInFull(row) ? 'received' : row.status}`}>{receivedInFull(row) ? 'received' : row.status === 'posted' ? 'confirmed' : row.status}</span></td>
      <td><button className="small-action" disabled={busy} onClick={() => void open(row.id)}>View bill</button></td>
    </tr>)}</tbody></table></div>}
    <Pagination total={filteredBills.length} page={currentPage} pageSize={pageSize} onPageChange={setPage}/>
  </section>
}

function PurchaseLineReceipt({ bill, line, disabled, onReceived }: { bill: PurchaseBill; line: PurchaseBill['lines'][number]; disabled: boolean; onReceived: () => Promise<void> }) {
  const keyRef = useRef<{ signature: string; key: string } | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function receive(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const quantity = Number(data.get('quantity'))
    const remaining = Number(line.quantity) - Number(line.received_quantity)
    if (!Number.isFinite(quantity) || quantity <= 0 || quantity > remaining) { setError(`Enter a quantity above zero and no more than ${remaining} ${line.unit}.`); return }
    const expiryDate = String(data.get('expiry') || '') || null
    const lotNumber = String(data.get('lot') || '').trim() || null
    const signature = JSON.stringify({ bill: bill.id, line: line.id, quantity, expiryDate, lotNumber })
    if (keyRef.current?.signature !== signature) keyRef.current = { signature, key: crypto.randomUUID() }
    setBusy(true); setError('')
    try {
      await receiveStock(line.product_id, quantity, 'godown', keyRef.current.key, {
        unit_cost: Number(line.unit_cost), expiry_date: expiryDate,
        lot_number: lotNumber,
        purchase_bill_line_id: line.id, supplier_id: bill.supplier_id,
      })
      keyRef.current = null
      form.reset()
      await onReceived()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not record this receipt.') }
    finally { setBusy(false) }
  }
  const remaining = Math.max(0, Number(line.quantity) - Number(line.received_quantity))
  return <form className="receive-form purchase-line-receipt" onSubmit={event => void receive(event)}>
    <p className="settings-description">Record a physical delivery into Godown. Munshi creates an internal lot ID; each partial arrival can have its own expiry date.</p>
    <label>Receipt quantity ({line.unit})<input name="quantity" type="number" min="0.001" step="any" max={remaining} defaultValue={remaining} required /></label>
    <label>Your lot number (optional)<input name="lot" maxLength={100} placeholder="Enter your internal lot label" /></label>
    <label>Expiry date (optional)<input name="expiry" type="date" /></label>
    <button className="small-action" disabled={disabled || busy}>{busy ? 'Recording…' : 'Record receipt'}</button>
    {error && <p className="error-card" role="alert">{error}</p>}
  </form>
}

function PaymentsCredit({ initialTarget }: { initialTarget: { kind: 'customer' | 'supplier'; id?: RecordId } | null }) {
  const { confirm, notify } = useDialogs()
  const [kind, setKind] = useState<'customer' | 'supplier'>(initialTarget?.kind ?? 'customer')
  const [customers, setCustomers] = useState<Awaited<ReturnType<typeof getCustomers>>>([])
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([])
  const [partyId, setPartyId] = useState(initialTarget?.id == null ? '' : String(initialTarget.id))
  const [balances, setBalances] = useState<Balances | null>(null)
  const [payments, setPayments] = useState<Payment[]>([])
  const [credit, setCredit] = useState<CreditOutstanding | null>(null)
  const [payables, setPayables] = useState<SupplierOutstanding | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [creditType, setCreditType] = useState<'none' | 'weekly' | 'monthly'>('none')
  const [creditLimit, setCreditLimit] = useState('0')
  const [billHistory, setBillHistory] = useState<{ billId: RecordId; rows: BillPayment[] } | null>(null)
  const [paymentForBill, setPaymentForBill] = useState<Record<string, string>>({})
  const parties = kind === 'customer' ? customers : suppliers

  async function refresh() {
    setBusy(true); setError('')
    try {
      setBalances(await getBalances())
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
    const selectedPartyId = partyId
    const selectedKind = kind
    const data = new FormData(event.currentTarget)
    const amount = Number(data.get('amount'))
    if (!Number.isFinite(amount) || amount <= 0) { setError('Enter a payment amount greater than zero.'); return }
    const formElement = event.currentTarget
    const approved = await confirm({ title: 'Record this payment?', message: `Record ${amount.toLocaleString('en-IN', { style: 'currency', currency: 'INR' })} ${selectedKind === 'customer' ? 'received from' : 'paid to'} the selected ${selectedKind}?`, confirmLabel: 'Record payment' })
    if (!approved) return
    setBusy(true); setError(''); setNotice('')
    try {
      const paidAt = new Date(String(data.get('paid_at')))
      if (Number.isNaN(paidAt.getTime())) throw new Error('Enter a valid payment date and time.')
      await recordPayment({ counterparty_type: selectedKind, customer_id: selectedKind === 'customer' ? selectedPartyId : undefined,
        supplier_id: selectedKind === 'supplier' ? selectedPartyId : undefined, direction: selectedKind === 'customer' ? 'in' : 'out',
        amount, method: String(data.get('method')), paid_at: paidAt.toISOString(),
        reference: String(data.get('reference') || '') || undefined }, crypto.randomUUID())
      setNotice('Payment recorded. Allocate it to posted bills to update outstanding balances.')
      notify('Payment recorded.')
      formElement.reset()
      await refresh()
    } catch (e) { const message = e instanceof Error ? e.message : 'Could not record payment.'; setError(message); notify(message, 'error') }
    finally { setBusy(false) }
  }

  async function allocate(payment: Payment, billId: RecordId, amount: number) {
    const approved = await confirm({ title: 'Allocate payment?', message: `Allocate ${amount.toLocaleString('en-IN', { style: 'currency', currency: 'INR' })} to the selected bill?`, confirmLabel: 'Allocate payment' })
    if (!approved) return
    setBusy(true); setError(''); setNotice('')
    try {
      await allocatePayment(payment.id, [{ bill_id: billId, amount }], crypto.randomUUID())
      setNotice('Payment allocated.')
      notify('Payment allocated.')
      await refresh()
    } catch (e) { const message = e instanceof Error ? e.message : 'Could not allocate payment.'; setError(message); notify(message, 'error') }
    finally { setBusy(false) }
  }

  async function showBillHistory(billId: RecordId) {
    if (String(billHistory?.billId) === String(billId)) { setBillHistory(null); return }
    setBusy(true); setError('')
    try {
      const rows = kind === 'customer' ? await getBillPayments(billId) : await getPurchaseBillPayments(billId)
      setBillHistory({ billId, rows })
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load bill payment history.') }
    finally { setBusy(false) }
  }

  async function savePolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!partyId || kind !== 'customer') return
    const policyPartyId = partyId
    const policyType = creditType
    const limit = Number(creditLimit)
    if (!Number.isFinite(limit) || limit < 0) { setError('Enter a valid nonnegative credit limit.'); return }
    const approved = await confirm({ title: 'Save customer credit policy?', message: `Save the ${policyType} policy with a credit limit of ${limit.toLocaleString('en-IN', { style: 'currency', currency: 'INR' })}?`, confirmLabel: 'Save policy' })
    if (!approved) return
    setBusy(true); setError(''); setNotice('')
    try {
      await setCustomerCreditPolicy(policyPartyId, { policy_type: policyType, limit_amount: limit, period_timezone: 'Asia/Kolkata' }, crypto.randomUUID())
      setNotice('Credit policy saved.')
      notify('Credit policy saved.')
      await refresh()
    } catch (e) { const message = e instanceof Error ? e.message : 'Could not save credit policy.'; setError(message); notify(message, 'error') }
    finally { setBusy(false) }
  }

  const localNow = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16) }
  const openPayments = payments.filter(payment => payment.unallocated_amount > 0)
  const accountRows = kind === 'customer' ? balances?.customers ?? [] : balances?.suppliers ?? []
  return <section className="data-section"><div className="card-top"><div><h3>Credit &amp; payments</h3><p className="settings-description">Review who owes you, what you owe suppliers, and every bill and payment on their account.</p></div><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div><Balance onOpen={nextKind => { setKind(nextKind); setPartyId(''); setBillHistory(null) }} /><DataButtons exports={[{ module: 'payments', label: 'payments' }]} />
    <div className="section-tabs" aria-label="Payment counterparty"><button aria-pressed={kind === 'customer'} onClick={() => { setKind('customer'); setPartyId(''); setBillHistory(null) }}>Customer credit</button><button aria-pressed={kind === 'supplier'} onClick={() => { setKind('supplier'); setPartyId(''); setBillHistory(null) }}>Supplier payables</button></div>
    {balances && <article className="data-card account-balance-list"><h4>{kind === 'customer' ? 'Customers who owe you' : 'Suppliers you owe'}</h4>{accountRows.length ? accountRows.map(row => <button type="button" className="data-row account-balance-row" key={row.id} onClick={() => { setPartyId(String(row.id)); setBillHistory(null) }}><span><strong>{row.name}</strong><small>{row.open_bills} open bill{row.open_bills === 1 ? '' : 's'}</small></span><strong>{money(Number(row.outstanding))}</strong></button>) : <p className="empty-note">No outstanding {kind === 'customer' ? 'customer balances' : 'supplier balances'}.</p>}</article>}
    <label className="field-label">{kind === 'customer' ? 'Customer' : 'Supplier'}<select value={partyId} onChange={e => setPartyId(e.target.value)}><option value="">Choose {kind}</option>{parties.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
    {error && <p className="error-card" role="alert">{error}</p>}{notice && <p className="success-card" role="status">{notice}</p>}
    {(credit || payables) && <><article className="stat-grid"><div className="stat-tile"><span>Invoiced</span><b>{money((credit ?? payables)!.invoiced)}</b></div><div className="stat-tile"><span>Paid</span><b>{money((credit ?? payables)!.paid)}</b></div><div className="stat-tile"><span>{kind === 'customer' ? 'Outstanding' : 'Payable'}</span><b>{money((credit ?? payables)!.outstanding)}</b></div></article>
      {kind === 'customer' && credit && <>
      <form className="receive-form" onSubmit={e => void savePolicy(e)}><h4>Credit policy</h4><label>Period<select value={creditType} onChange={e => setCreditType(e.target.value as typeof creditType)}><option value="none">No credit</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option></select></label><label>Limit (₹)<input type="number" min="0" step="0.01" value={creditLimit} onChange={e => setCreditLimit(e.target.value)}/></label><button className="primary-action" disabled={busy}>Save credit policy</button></form>
      <h4>Posted sales bills</h4></>}
      {kind === 'supplier' && <h4>Posted purchase bills</h4>}
      {(credit ?? payables)!.bills.length ? <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Bill</th><th>Date</th><th>Total</th><th>Paid</th><th>Outstanding</th><th>History / allocation</th></tr></thead><tbody>{(credit ?? payables)!.bills.map(bill => {
        const allocatable = openPayments.filter(payment => payment.direction === (kind === 'customer' ? 'in' : 'out'))
        const selectedId = paymentForBill[String(bill.bill_id)] || String(allocatable[0]?.id ?? '')
        const payment = allocatable.find(row => String(row.id) === selectedId)
        const allocationAmount = payment ? Math.min(payment.unallocated_amount, bill.outstanding) : 0
        return <Fragment key={bill.bill_id}><tr><td>{bill.bill_number || `#${String(bill.bill_id).slice(0, 8)}`}</td><td>{new Date(bill.bill_date).toLocaleDateString('en-IN')}</td><td>{money(Number(bill.total))}</td><td>{money(Number(bill.paid))}</td><td><strong>{money(Number(bill.outstanding))}</strong></td><td><div className="row-actions"><button className="small-action" disabled={busy} onClick={() => void showBillHistory(bill.bill_id)}>{String(billHistory?.billId) === String(bill.bill_id) ? 'Hide history' : 'Payment history'}</button>{bill.outstanding > 0 && allocatable.length > 0 && <><select aria-label={`Payment to allocate to bill ${bill.bill_number}`} value={selectedId} onChange={event => setPaymentForBill(current => ({ ...current, [String(bill.bill_id)]: event.target.value }))}>{allocatable.map(row => <option key={row.id} value={row.id}>{new Date(row.paid_at).toLocaleDateString('en-IN')} · {money(Number(row.unallocated_amount))} unallocated · {row.method}</option>)}</select><button className="primary-action" disabled={busy || !payment || allocationAmount <= 0} onClick={() => payment && void allocate(payment, bill.bill_id, allocationAmount)}>Allocate {money(Number(allocationAmount))}</button></>}</div></td></tr>{billHistory?.rows && String(billHistory.billId) === String(bill.bill_id) && <tr><td colSpan={6}><strong>Bill payment history</strong>{billHistory.rows.length ? billHistory.rows.map(row => <p key={`${row.id}-${row.allocated_at}`}>{new Date(row.paid_at).toLocaleString('en-IN')} · {row.method}{row.reference ? ` · ${row.reference}` : ''} · {money(Number(row.allocated_amount))} allocated</p>) : <p className="empty-note">No payments allocated to this bill yet.</p>}</td></tr>}</Fragment>
      })}</tbody></table></div> : <p className="empty-note">No posted bills are recorded for this {kind} yet.</p>}
    </>}
    <form className="receive-form" onSubmit={e => void savePayment(e)}><h4>{kind === 'customer' ? 'Record customer payment' : 'Record supplier payment'}</h4><label>Amount (₹)<input name="amount" type="number" min="0.01" step="0.01" required/></label><label>Method<input name="method" required maxLength={40} placeholder="Cash, UPI, bank transfer"/></label><label>Paid at<input name="paid_at" type="datetime-local" required defaultValue={localNow()}/></label><label>Reference<input name="reference" maxLength={200}/></label><button className="primary-action" disabled={busy || !partyId}>Record payment</button></form>
    <h4>{kind === 'customer' ? 'Customer receipts and credit history' : 'Supplier payment history'}</h4>{!busy && !payments.length && <p className="empty-note">No payments recorded for this {kind}.</p>}{payments.length > 0 && <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Date</th><th>{kind === 'customer' ? 'Received' : 'Paid'}</th><th>Method</th><th>Reference</th><th>Allocated to bills</th><th>Unallocated</th></tr></thead><tbody>{payments.map(payment => <tr key={payment.id}><td>{new Date(payment.paid_at).toLocaleString('en-IN')}</td><td><strong>{money(Number(payment.amount))}</strong></td><td>{payment.method}</td><td>{payment.reference || '—'}</td><td>{money(Number(payment.allocated_amount))}</td><td>{money(Number(payment.unallocated_amount))}</td></tr>)}</tbody></table></div>}
  </section>
}

function DataTools() {
  const [module, setModule] = useState<'products' | 'customers' | 'suppliers'>('products'); const [file, setFile] = useState<File | null>(null); const [preview, setPreview] = useState<ImportPreview | null>(null); const [error, setError] = useState(''); const [busy, setBusy] = useState(false); const [message, setMessage] = useState('')
  async function inspect() { if (!file) { setError('Choose a CSV or XLSX file.'); return } setBusy(true); setError(''); setMessage(''); try { setPreview(await previewImport(module, file)) } catch (e) { setError(e instanceof Error ? e.message : 'Could not preview import.') } finally { setBusy(false) } }
  async function commit() { if (!preview || preview.status !== 'ready') return; setBusy(true); setError(''); try { const result = await commitImport(preview.id); setMessage(`${result.counts.committed ?? 0} records imported successfully.`); setPreview(null); setFile(null) } catch (e) { setError(e instanceof Error ? e.message : 'Could not commit import.') } finally { setBusy(false) } }
  async function exportFile(format: 'csv' | 'xlsx') { setBusy(true); setError(''); try { await downloadExport(module, format) } catch (e) { setError(e instanceof Error ? e.message : 'Could not export data.') } finally { setBusy(false) } }
  return <section className="data-section"><h3>Import or export records</h3><p className="settings-description">Imports are validated before changes are committed. Fix every invalid row before committing. Exports download the selected shop data.</p><label className="field-label">Data type<select value={module} onChange={e => { setModule(e.target.value as typeof module); setPreview(null); setFile(null) }}><option value="products">Products</option><option value="customers">Customers</option><option value="suppliers">Suppliers</option></select></label><div className="row-actions data-tool-icons"><button type="button" className="small-action data-icon-button" aria-label="Download CSV" title="Download CSV" disabled={busy} onClick={() => void exportFile('csv')}><Icon name="download" /></button><button type="button" className="small-action data-icon-button" aria-label="Download Excel file" title="Download Excel file" disabled={busy} onClick={() => void exportFile('xlsx')}><Icon name="file-spreadsheet" /></button></div><label className="field-label">Import file<input type="file" accept=".csv,.xlsx,.xlsm" onChange={e => { setFile(e.target.files?.[0] ?? null); setPreview(null) }}/></label><button className="primary-action" disabled={busy || !file} onClick={() => void inspect()}>{busy ? 'Working…' : 'Preview import'}</button>{error && <p className="error-card" role="alert">{error}</p>}{message && <p className="success-card" role="status">{message}</p>}{preview && <article className="data-card"><div className="card-top"><strong>Import preview · {preview.status}</strong><span>{preview.counts.valid} valid · {preview.counts.invalid} invalid</span></div>{preview.rows.slice(0, 20).map(row => <p key={row.row_number}>Row {row.row_number}: {String(row.data.name ?? '')} · {row.status}{row.errors.length ? ` · ${row.errors.join('; ')}` : ''}</p>)}{preview.rows.length > 20 && <p>Showing first 20 of {preview.rows.length} rows.</p>}<button className="primary-action" disabled={busy || preview.status !== 'ready'} onClick={() => void commit()}>Commit valid import</button></article>}</section>
}

function Reminders({ onNavigate }: { onNavigate?: (page: 'Customers' | 'Suppliers' | 'Product information' | 'Purchases') => void }) {
  const [rows, setRows] = useState<Reminder[]>([])
  const [linkable, setLinkable] = useState<{ type: string; id: RecordId; label: string }[]>([])
  const [status, setStatus] = useState<'active' | 'due' | 'upcoming' | 'completed' | 'cancelled' | 'all'>('active')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState<{ id: RecordId; reason: string; dueAt: string } | null>(null)
  const [history, setHistory] = useState<{ id: RecordId; rows: ReminderHistory[] } | null>(null)

  useEffect(() => {
    Promise.all([getItems(), getCustomers(), getSuppliers(), getPurchases()]).then(([products, customers, suppliers, purchases]) => {
      setLinkable([
        ...products.map(row => ({ type: 'product', id: row.id, label: `Product · ${row.label}` })),
        ...customers.map(row => ({ type: 'customer', id: row.id, label: `Customer · ${row.name}` })),
        ...suppliers.map(row => ({ type: 'supplier', id: row.id, label: `Supplier · ${row.name}` })),
        ...purchases.map(row => ({ type: 'purchase_bill', id: row.id, label: `Purchase · ${row.bill_number || row.id}` })),
      ])
    }).catch(() => { /* Reminder creation remains available when link targets cannot load. */ })
  }, [])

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
    const linkValue = String(form.get('linked_entity') || '')
    const [linked_entity_type, linkedId] = linkValue ? linkValue.split(':') : ['', '']
    const linkedTarget = linkable.find(row => row.type === linked_entity_type && String(row.id) === linkedId)
    setBusy(true); setError('')
    try { await createReminder({ reason, due_at: dueAt.toISOString(), ...(linkedTarget ? { linked_entity_type, linked_entity_id: linkedTarget.id } : {}) }); formElement.reset(); await refresh() }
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
      <label>Reminder<input name="reason" required maxLength={500} placeholder="e.g. Call Ravi" /></label>
      <label>Due date and time<input name="due_at" type="datetime-local" required defaultValue={localDateTime(new Date(Date.now() + 24 * 60 * 60 * 1000))} /></label>
      <label>Link to a record<select name="linked_entity" defaultValue=""><option value="">No linked record</option>{linkable.map(row => <option key={`${row.type}:${row.id}`} value={`${row.type}:${row.id}`}>{row.label}</option>)}</select></label>
      <button className="primary-action" disabled={busy}>Add reminder</button>
    </form>
    {error && <p className="error-card" role="alert">{error}</p>}
    <label className="field-label">Show reminders<select value={status} onChange={event => setStatus(event.target.value as typeof status)}><option value="active">Due and upcoming</option><option value="due">Due now</option><option value="upcoming">Upcoming</option><option value="completed">Completed</option><option value="cancelled">Cancelled</option><option value="all">All</option></select></label>
    {!busy && rows.length === 0 && <p className="empty-card">No reminders in this view.</p>}
    {rows.length > 0 && <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Reminder</th><th>Due</th><th>Status</th><th>Actions</th></tr></thead><tbody>{rows.map(reminder => <Fragment key={reminder.id}><tr>
      <td><strong>{reminder.reason}</strong>{reminder.linked_entity_type && <small>Linked {reminder.linked_entity_type} · {String(reminder.linked_entity_id)}</small>}{['customer', 'supplier', 'product', 'purchase_bill'].includes(reminder.linked_entity_type ?? '') && <button type="button" className="small-action" onClick={() => { const destination = reminder.linked_entity_type === 'customer' ? 'Customers' : reminder.linked_entity_type === 'supplier' ? 'Suppliers' : reminder.linked_entity_type === 'product' ? 'Product information' : 'Purchases'; onNavigate?.(destination) }}>Open linked area</button>}</td>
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
