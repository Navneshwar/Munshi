import { useEffect, useRef, useState } from 'react'
import { cancelBill, completeBill, createBill, getBills, getCustomerOutstanding, getCustomers, getItems, getSettings, parseApiDate, type Bill, type ShopSettings, type CreditOutstanding, type CustomerProfile, type RecordId, type StockItem } from '../api'
import Pagination from '../components/Pagination'
import { voidUnpaidBill } from '../api'
import { useDialogs } from '../components/DialogProvider'
import { Badge, CardHeader, Icon, Modal, button, card, input, money, primary, screen, textLink } from '../components/ui'

type Line = { item_id: RecordId; qty: string; price_tier: 'retail' | 'wholesale'; tax_percent: string }
const billDate = (bill: Bill) => parseApiDate(bill.completed_at ?? bill.created_at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
// PostgreSQL bill IDs are UUIDs; the first 8 characters are enough to tell bills apart on screen.
const billNo = (id: RecordId) => String(id).length > 12 ? String(id).slice(0, 8).toUpperCase() : String(id)
const statusTone = (status: Bill['status']) => status === 'completed' ? 'green' : status === 'draft' ? 'amber' : 'neutral'
const statusLabel = (status: Bill['status']) => status[0].toUpperCase() + status.slice(1)

// One badge: completed bills show Cash/Credit and payment state; drafts and cancelled bills show their status.
function BillBadge({ bill }: { bill: Bill }) {
  if (bill.status !== 'completed' || !bill.bill_type) return <Badge tone={statusTone(bill.status)}>{statusLabel(bill.status)}</Badge>
  return <Badge tone="green">{bill.bill_type === 'cash' ? 'Cash' : 'Credit'}{bill.payment_status ? ` · ${bill.payment_status}` : ''}</Badge>
}

function BillDetails({ bill }: { bill: Bill }) {
  const [shop, setShop] = useState<ShopSettings | null>(null)
  useEffect(() => { void getSettings().then(setShop).catch(() => setShop(null)) }, [])
  return <div className="px-5 py-5">
    {shop && <div className="mb-4 border-b border-line pb-3 text-center"><div className="text-lg font-bold">{shop.shop_name}</div>
      {[shop.address, shop.phone && `Phone ${shop.phone}`, shop.gstin && `GSTIN ${shop.gstin}`].filter(Boolean).map(text => <div key={String(text)} className="text-sm text-muted">{text}</div>)}</div>}
    <div className="flex flex-wrap items-center justify-between gap-3"><div><div className="font-semibold">{bill.customer || 'Walk-in customer'}</div><div className="mt-1 text-sm text-muted">{billDate(bill)}</div></div><BillBadge bill={bill} /></div>
    <div className="mt-5 overflow-x-auto rounded-lg border border-line"><table className="w-full border-collapse text-left text-sm"><thead className="border-b border-line bg-[#f3f6f3] text-muted"><tr>{['Product', 'Qty', 'Price', 'GST rate', 'GST amount', 'Line total'].map(h => <th key={h} scope="col" className="px-4 py-2.5 font-semibold whitespace-nowrap">{h}</th>)}</tr></thead>
      <tbody className="divide-y divide-line">{bill.lines.map(line => <tr key={line.id}><td className="px-4 py-2.5">{line.label}<small className="block">HSN {line.hsn_code_snapshot ?? 'Not recorded'} · {line.price_tier ?? 'retail'}</small>{line.brand_snapshot ? <span className="block text-xs text-muted">{line.brand_snapshot}</span> : null}</td><td className="px-4 py-2.5 whitespace-nowrap">{line.qty} {line.unit}</td><td className="px-4 py-2.5 whitespace-nowrap">{money(line.unit_price_inr)}</td><td className="px-4 py-2.5 whitespace-nowrap">{line.tax_rate_snapshot == null ? "—" : `${line.tax_rate_snapshot}%`}</td><td className="px-4 py-2.5 whitespace-nowrap">{money(line.tax ?? 0)}</td><td className="px-4 py-2.5 whitespace-nowrap">{money(line.amount_inr)}</td></tr>)}</tbody></table></div>
    {!!bill.tax_total && <dl className="mt-5 mb-0 flex justify-between text-sm"><dt className="text-muted">GST</dt><dd className="m-0 font-semibold">{money(bill.tax_total)}</dd></dl>}
    <dl className="mt-3 mb-0 flex justify-between border-t border-line pt-3 text-base font-bold"><dt>Grand total</dt><dd className="m-0">{money(bill.total_inr)}</dd></dl>
  </div>
}

function BillHistory({ bills, onNew, onRefresh }: { bills: Bill[]; onNew: () => void; onRefresh: () => void }) {
  const { prompt, confirm, notify } = useDialogs()
  const [voiding, setVoiding] = useState(false)
  const voidKey = useRef<{ signature: string; key: string } | null>(null)
  async function voidSelected(bill: Bill) {
    const reason = await prompt({ title: 'Void unpaid bill', label: 'Reason', validate: value => value.trim() ? null : 'Enter a reason.' })
    if (!reason?.trim() || !await confirm({ title: 'Restore this sale to stock?', message: 'Void this unpaid bill and return its items to the original Showcase lots. Paid bills require a refund and cannot use this action.', confirmLabel: 'Void bill', destructive: true })) return
    const signature = `${bill.id}:${reason}`
    if (voidKey.current?.signature !== signature) voidKey.current = { signature, key: crypto.randomUUID() }
    setVoiding(true)
    try { await voidUnpaidBill(bill.id, reason, voidKey.current.key); voidKey.current = null; setSelected(null); notify('Unpaid bill voided; stock restored.', 'success'); onRefresh() }
    catch (error) { notify(error instanceof Error ? error.message : 'Could not void bill.', 'error') }
    finally { setVoiding(false) }
  }
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<Bill | null>(null)
  const matching = bills.filter(bill => `${billNo(bill.id)} ${bill.customer ?? 'walk-in'} ${bill.status} ${bill.lines.map(line => `${line.label} ${line.brand_snapshot ?? ''}`).join(' ')}`.toLowerCase().includes(query.trim().toLowerCase()))
  const pageSize = 10
  const current = Math.min(page, Math.max(1, Math.ceil(matching.length / pageSize)))
  const visible = matching.slice((current - 1) * pageSize, current * pageSize)
  return <>
    <div className="mb-6 flex flex-wrap items-center justify-between gap-4"><h1 className="m-0 text-[30px] leading-tight font-bold tracking-[-1.05px] sm:text-[34px]">Sales / Billing</h1><button className={primary} onClick={onNew}><Icon name="plus" /> New Bill</button></div>
    <section className={`${card} overflow-hidden`}>
      <CardHeader title="Bill history" icon="receipt" />
      <div className="flex flex-wrap items-center gap-3 px-5 py-4"><label className="relative w-full max-w-md"><Icon name="search" className="pointer-events-none absolute top-3.5 left-3 text-muted" size={16} /><input className={`${input} w-full pl-9`} type="search" aria-label="Search bill history" placeholder="Search by bill no., customer, or product…" value={query} onChange={e => { setQuery(e.target.value); setPage(1) }} /></label></div>
      <div className="overflow-x-auto"><table aria-label="Bill history" className="w-full border-collapse text-left text-sm"><thead className="border-b border-line bg-[#f3f6f3] text-muted"><tr>{['Bill No.', 'Customer', 'Date', 'Amount', 'Status'].map(h => <th key={h} scope="col" className={`px-4 py-2.5 font-semibold whitespace-nowrap ${h === 'Date' ? 'hidden sm:table-cell' : ''}`}>{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-line">
          {visible.map(bill => <tr key={bill.id} className="hover:bg-[#f8faf8]"><td className="px-4 py-1 whitespace-nowrap"><button className={`${textLink} border-0 bg-transparent p-0`} aria-label={`View bill ${billNo(bill.id)}`} onClick={() => setSelected(bill)}>#{billNo(bill.id)}</button></td><td className="px-4 py-2.5">{bill.customer || 'Walk-in'}</td><td className="hidden px-4 py-2.5 whitespace-nowrap sm:table-cell">{billDate(bill)}</td><td className="px-4 py-2.5 font-semibold whitespace-nowrap">{money(bill.total_inr)}</td><td className="px-4 py-2.5"><BillBadge bill={bill} /></td></tr>)}
          {!matching.length && <tr><td colSpan={5} className="px-4 py-2.5 text-muted">{bills.length ? 'No bills match your search.' : 'No bills yet. Create the first one with New Bill.'}</td></tr>}
        </tbody></table></div>
      {matching.length > pageSize && <div className="px-5 pb-4"><Pagination total={matching.length} page={current} pageSize={pageSize} onPageChange={setPage} /></div>}
    </section>
    {selected && <Modal title={`Bill #${billNo(selected.id)}`} onClose={() => setSelected(null)}><BillDetails bill={selected} />{selected.bill_type === 'credit' && selected.payment_status === 'unpaid' && <div className="px-5 pb-5"><button className={button} disabled={voiding} onClick={() => void voidSelected(selected)}>Void unpaid bill</button></div>}</Modal>}
  </>
}

function NewBill({ items, customers, onBack, onCompleted }: { items: StockItem[]; customers: CustomerProfile[]; onBack: () => void; onCompleted: () => Promise<void> }) {
  const [customerId, setCustomerId] = useState('')
  const [billType, setBillType] = useState<'cash' | 'credit'>('cash')
  const [credit, setCredit] = useState<CreditOutstanding | null>(null)
  const [query, setQuery] = useState('')
  const [searching, setSearching] = useState(false)
  const [lines, setLines] = useState<Line[]>([])
  const [confirming, setConfirming] = useState(false)
  const [receipt, setReceipt] = useState<Bill | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const draftKey = useRef<{ signature: string; key: string } | null>(null)
  const customerSelect = useRef<HTMLSelectElement>(null)

  useEffect(() => {
    setCredit(null)
    if (customerId) void getCustomerOutstanding(customerId).then(setCredit).catch(() => setCredit(null))
  }, [customerId])

  const product = (id: RecordId) => items.find(item => String(item.id) === String(id))
  const results = items.filter(item => `${item.label} ${item.brand ?? ''}`.toLowerCase().includes(query.trim().toLowerCase())).slice(0, 8)
  const priced = lines.map(line => ({ line, item: product(line.item_id), qty: Number(line.qty) }))
  const unitPrice = (row: typeof priced[number]) => row.line.price_tier === 'wholesale' ? row.item?.wholesale_price : row.item?.price_inr
  const lineNet = (row: typeof priced[number]) => (unitPrice(row) ?? 0) * (Number.isInteger(row.qty) && row.qty > 0 ? row.qty : 0)
  const subtotal = priced.reduce((sum, row) => sum + lineNet(row), 0)
  const gst = priced.reduce((sum, row) => sum + Math.round(lineNet(row) * Number(row.line.tax_percent)) / 100, 0)
  const total = subtotal + gst

  function add(item: StockItem) {
    setError(''); setQuery(''); setSearching(false)
    setLines(current => current.some(line => String(line.item_id) === String(item.id)) ? current.map(line => String(line.item_id) === String(item.id) ? { ...line, qty: String(Math.min(Number(line.qty) + 1, item.showcase)) } : line) : [...current, { item_id: item.id, qty: '1', price_tier: item.price_inr == null ? 'wholesale' : 'retail', tax_percent: String(item.tax_rate ?? 0) }])
  }
  function review() {
    if (priced.some(row => !/^[0-9]{6}$/.test(row.item?.hsn_code ?? ''))) { setError('Every product needs a six-digit HSN. Open Items → Edit to set it.'); return }
    if (priced.some(row => unitPrice(row) == null)) { setError('Set the selected retail or wholesale price for every product.'); return }
    if (priced.some(row => !row.line.tax_percent.trim() || !Number.isFinite(Number(row.line.tax_percent)) || Number(row.line.tax_percent) < 0 || Number(row.line.tax_percent) > 100)) { setError('Enter a GST rate from 0 to 100 for every product. Use 0 for no GST.'); return }
    const clean = priced.map(row => ({ item_id: row.line.item_id, qty: row.qty, price_tier: row.line.price_tier, tax_percent: Number(row.line.tax_percent) }))
    if (!clean.length) { setError('Add at least one product to the bill.'); return }
    if (billType === 'credit' && !customerId) { setError('Choose the customer for this credit bill.'); customerSelect.current?.focus(); return }
    if (clean.some(row => !Number.isInteger(row.qty) || row.qty < 1)) { setError('Enter a whole quantity above zero for every line.'); return }
    const over = priced.find(row => row.item && row.qty > row.item.showcase)
    if (over) { setError(`Only ${over.item!.showcase} of ${over.item!.label} in showcase.`); return }
    setError(''); setConfirming(true)
  }
  // Nothing is saved until the owner confirms; the draft is created and completed in one go.
  async function complete() {
    const clean = priced.map(row => ({ item_id: row.line.item_id, qty: row.qty, price_tier: row.line.price_tier, tax_percent: Number(row.line.tax_percent) }))
    setBusy(true); setError('')
    let saved: Bill | null = null
    try {
      const signature = JSON.stringify({ customerId, billType, clean })
      if (!draftKey.current || draftKey.current.signature !== signature) draftKey.current = { signature, key: crypto.randomUUID() }
      saved = await createBill({ idempotency_key: draftKey.current.key, customer_id: customerId || null, bill_type: billType, lines: clean })
      const completed = await completeBill(saved.id)
      if (completed.status !== 'completed') throw new Error('Munshi has not confirmed bill completion yet.')
      draftKey.current = null; setConfirming(false); setReceipt(completed)
      await onCompleted()
    } catch (reason) {
      if (saved) { void cancelBill(saved.id).catch(() => undefined); draftKey.current = null } // no orphan draft
      setConfirming(false); setError(reason instanceof Error ? reason.message : 'Could not complete this bill.')
    } finally { setBusy(false) }
  }

  return <>
    <button onClick={onBack} className={`${textLink} mb-2 border-0 bg-transparent p-0`}><Icon name="arrow" size={16} className="rotate-180" /> Bill history</button>
    <h1 className="mt-0 mb-5 text-[30px] leading-tight font-bold tracking-[-.8px]">New Bill</h1><p className="mb-5 text-sm text-muted">Choose cash or credit, add products, select retail or wholesale pricing and check each GST rate. Review the total before confirming. Stock is deducted only on confirmation.</p>
    <section className={`${card} mb-5`}><CardHeader title="Customer" icon="users" /><div className="grid gap-4 px-5 py-4 lg:grid-cols-[1.25fr_2fr] lg:items-end">
      <div className="grid gap-1.5 text-sm font-semibold lg:col-span-2">Bill type<div className="bill-type-toggle" role="group" aria-label="Bill type"><button type="button" aria-pressed={billType === 'cash'} onClick={() => setBillType('cash')}>Cash bill</button><button type="button" aria-pressed={billType === 'credit'} onClick={() => { setBillType('credit'); if (!customerId) customerSelect.current?.focus() }}>Credit bill</button></div><span className="text-sm font-normal text-muted">{billType === 'cash' ? 'Paid now. Marked paid when the bill is completed.' : customerId ? 'Added to the customer’s outstanding until they pay.' : 'Choose the customer below: a credit bill needs someone to owe the amount.'}</span></div>
      <label className="grid gap-1.5 text-sm font-semibold">Customer<select ref={customerSelect} className={`${input} w-full`} value={customerId} onChange={e => setCustomerId(e.target.value)}><option value="">Walk-in customer</option>{customers.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}</select></label>
      {customerId && <div className="grid grid-cols-2 gap-3 rounded-lg bg-canvas px-3.5 py-2.5 text-sm"><div><div className="text-muted">Current outstanding</div><div className="mt-1 font-semibold">{credit ? money(credit.outstanding) : 'Unavailable'}</div></div>{billType === 'credit' && <div><div className="text-muted">Outstanding after sale</div><div className="mt-1 font-semibold">{credit ? money(credit.outstanding + total) : 'Unavailable'}</div></div>}</div>}
    </div></section>
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,2.2fr)_minmax(290px,1fr)]">
      <section className={card}><CardHeader title="Bill items" icon="box" />
        <div className="relative px-5 py-4" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setSearching(false) }}>
          <label className="relative block"><Icon name="search" size={17} className="pointer-events-none absolute top-3.5 left-3 text-muted" /><input type="search" aria-label="Search products" placeholder="Search products to add…" className={`${input} w-full pl-9`} value={query} onFocus={() => setSearching(true)} onChange={e => { setQuery(e.target.value); setSearching(true) }} onKeyDown={e => { if (e.key === 'Escape') setSearching(false) }} /></label>
          {searching && <ul aria-label="Matching products" className="absolute inset-x-5 top-[62px] z-20 m-0 max-h-64 list-none divide-y divide-line overflow-auto rounded-lg border border-line bg-white p-0 shadow-lg">{results.length ? results.map(item => {
            const blocked = item.price_inr == null && item.wholesale_price == null ? 'Price unknown' : item.showcase < 1 ? 'None in showcase' : ''
            return <li key={item.id}><button disabled={!!blocked} onClick={() => add(item)} className="flex min-h-11 w-full flex-wrap items-center justify-between gap-1 border-0 bg-white px-3 py-2 text-left text-sm hover:bg-mint disabled:opacity-60"><span><span className="font-semibold">{item.label}</span>{item.brand && <span className="block text-xs text-muted">{item.brand}</span>}</span><span className="text-muted">{blocked || `${item.showcase} in showcase · ${money(item.price_inr ?? item.wholesale_price ?? 0)}`}</span></button></li>
          }) : <li className="p-3 text-sm text-muted">No products found.</li>}</ul>}
        </div>
        {!lines.length && <div className="mx-5 mb-5 grid justify-items-center rounded-xl border border-dashed border-line bg-canvas px-4 py-10 text-center"><span className="mb-3 grid size-10 place-items-center rounded-lg bg-mint text-pine"><Icon name="box" /></span><p className="m-0 font-semibold">Search above to add a product</p></div>}
        {!!lines.length && <div className="divide-y divide-line border-t border-line">{priced.map(({ line, item }) => <div className="px-5 py-4" key={String(line.item_id)}>
          <div className="mb-2 flex items-center justify-between gap-2"><div className="min-w-0"><p className="m-0 text-sm font-bold">{item?.label ?? `Item ${line.item_id}`}</p>{item?.brand && <p className="mt-1 mb-0 text-xs text-muted">{item.brand}</p>}<p className="mt-1 mb-0 text-sm text-muted">{item ? `${item.showcase} in showcase · ${item.price_inr == null && item.wholesale_price == null ? 'Price unknown' : `${money(line.price_tier === 'wholesale' ? item.wholesale_price ?? 0 : item.price_inr ?? 0)} each`}${item.tax_rate == null ? '' : ` · GST ${item.tax_rate}%`}` : 'Not in catalogue'}</p></div><button aria-label={`Remove ${item?.label ?? line.item_id} ${item?.brand ?? ''}`} onClick={() => { setLines(current => current.filter(row => row !== line)); setError('') }} className="grid size-11 shrink-0 place-items-center rounded-lg border border-line bg-white text-muted hover:bg-canvas"><Icon name="trash" size={16} /></button></div>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="grid gap-1 text-sm font-medium">Price type<select aria-label={`Price type for ${item?.label ?? line.item_id}`} className={input} value={line.price_tier} onChange={e => setLines(current => current.map(row => row === line ? { ...row, price_tier: e.target.value as Line['price_tier'] } : row))}><option value="retail" disabled={item?.price_inr == null}>Retail{item?.price_inr == null ? ' — price not set' : ` · ${money(item.price_inr)}`}</option><option value="wholesale" disabled={item?.wholesale_price == null}>Wholesale{item?.wholesale_price == null ? ' — price not set' : ` · ${money(item.wholesale_price)}`}</option></select></label>
            <label className="grid gap-1 text-sm font-medium">GST (%)<input aria-label={`GST for ${item?.label ?? line.item_id}`} className={input} type="number" min="0" max="100" step="0.01" value={line.tax_percent} onChange={e => setLines(current => current.map(row => row === line ? { ...row, tax_percent: e.target.value } : row))}/><small>Use 0 for no GST on this sale. HSN: {item?.hsn_code ?? 'Missing — edit product'}</small></label>
            <label className="grid min-w-0 gap-1 text-sm font-medium">Quantity<input aria-label={`Quantity for ${item?.label ?? line.item_id}`} type="number" min="1" max={item?.showcase} step="1" className={input} value={line.qty} onChange={e => { setLines(current => current.map(row => row === line ? { ...row, qty: e.target.value } : row)); setError('') }} /></label>
          </div>
        </div>)}</div>}
      </section>
      <section className={card}><CardHeader title="Bill summary" icon="receipt" /><div className="px-5 py-4">
        <dl className="m-0 space-y-3 text-sm">
          <div className="flex justify-between gap-3"><dt className="text-muted">Subtotal</dt><dd className="m-0 font-semibold">{money(subtotal)}</dd></div>
          <div className="flex justify-between gap-3"><dt className="text-muted">GST (per bill item)</dt><dd className="m-0 font-semibold">{money(gst)}</dd></div>
          <div className="flex justify-between gap-3 border-t border-line pt-3 text-base font-bold"><dt>Grand total</dt><dd className="m-0">{money(total)}</dd></div>
        </dl>
        
        {error && <p role="alert" className="mt-3 mb-0 rounded-lg bg-[#fbf0df] p-2.5 text-sm font-medium text-[#724616]">{error}</p>}
        <button className={`${primary} mt-4 w-full`} disabled={busy || !lines.length} onClick={review}><Icon name="check" size={17} />Complete bill</button>
      </div></section>
    </div>
    {confirming && <Modal title="Confirm bill" onClose={() => setConfirming(false)}>
      <div className="px-5 py-4 text-sm">
        <p className="m-0 font-semibold">{customers.find(person => String(person.id) === customerId)?.name ?? 'Walk-in customer'} · {billType === 'cash' ? 'Cash' : 'Credit'}</p>
        <ul className="mt-3 mb-0 list-none space-y-1 p-0">{priced.map(row => <li key={String(row.line.item_id)} className="flex justify-between gap-3"><span>{row.qty} × {row.item?.label}</span><span>{money(lineNet(row))}</span></li>)}</ul>
        <dl className="mt-3 mb-0 flex justify-between border-t border-line pt-3 text-base font-bold"><dt>Grand total</dt><dd className="m-0">{money(total)}</dd></dl>
        <p className="mt-3 mb-0 text-pine">Stock is reduced when you confirm.</p>
      </div>
      <div className="flex flex-wrap justify-end gap-2 border-t border-line px-5 py-4"><button className={button} disabled={busy} onClick={() => setConfirming(false)}>Back to edit</button><button className={primary} disabled={busy} onClick={() => void complete()}>{busy ? 'Completing…' : 'Confirm & complete'}</button></div>
    </Modal>}
    {receipt && <Modal title={`Bill #${billNo(receipt.id)} completed`} onClose={onBack}><BillDetails bill={receipt} /><div className="flex justify-end border-t border-line px-5 py-4"><button className={primary} onClick={onBack}>View bill history</button></div></Modal>}
  </>
}

export default function Billing() {
  const [items, setItems] = useState<StockItem[]>([])
  const [customers, setCustomers] = useState<CustomerProfile[]>([])
  const [bills, setBills] = useState<Bill[]>([])
  const [mode, setMode] = useState<'history' | 'new'>('history')
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  async function load() {
    setBusy(true); setError('')
    try {
      const [products, people, history] = await Promise.all([getItems(), getCustomers(), getBills()])
      setItems(products); setCustomers(people); setBills(history)
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load billing data.') }
    finally { setBusy(false) }
  }
  useEffect(() => { void load() }, [])

  return <section className={screen}>
    {error && <p className="mb-5 rounded-lg bg-[#fbf0df] p-3 text-sm font-medium text-[#724616]" role="alert">{error}</p>}
    {busy && !bills.length && !items.length && !error && <p className={`${card} mb-5 p-5 text-sm text-muted`}>Loading bills…</p>}
    {mode === 'history'
      ? <BillHistory bills={bills} onRefresh={() => void load()} onNew={() => setMode('new')} />
      : <NewBill items={items} customers={customers} onBack={() => setMode('history')} onCompleted={load} />}
  </section>
}
