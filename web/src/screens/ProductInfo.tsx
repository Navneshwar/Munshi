import { useEffect, useState, type FormEvent } from 'react'
import { getCatalogue, getProductInformation, receiveStock, type CatalogueProduct, type ProductInformation } from '../api'
import { DotList, LineChart, PeriodPicker, defaultPeriod, periodRange, pointLabel } from '../components/charts'
import DataButtons from '../components/DataButtons'
import Pagination from '../components/Pagination'
import { Badge, money } from '../components/ui'

type Tab = 'Overview' | 'Batches / Lots' | 'Sales History'
const tabs: Tab[] = ['Overview', 'Batches / Lots', 'Sales History']
const soon = (expiry: string | null) => !!expiry && new Date(expiry).getTime() - Date.now() < 30 * 86400000

// Product information, laid out as in the "Refine Dashboard Billing" design: header, four tiles, three tabs.
export default function ProductInfo() {
  const [products, setProducts] = useState<CatalogueProduct[]>([])
  const [selected, setSelected] = useState('')
  const [choice, setChoice] = useState(defaultPeriod('Monthly'))
  const [info, setInfo] = useState<ProductInformation | null>(null)
  const [tab, setTab] = useState<Tab>('Overview')
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  const [page, setPage] = useState(1)
  const [start, end] = periodRange(choice.period, choice.reference, choice.year, choice.custom)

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
    if (!start || !end || start > end) { setError('Choose a valid start and end date.'); return }
    setBusy(true); setError('')
    getProductInformation(selected, { start, end }).then(result => { if (active) { setInfo(result); setPage(1) } })
      .catch(e => { if (active) setError(e instanceof Error ? e.message : 'Could not load product information.') })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [selected, start, end, reload])

  const unit = info?.base_unit ?? 'pcs'
  const stock = info ? info.locations.reduce((sum, location) => sum + location.quantity, 0) : 0
  const low = info ? stock <= info.reorder_level : false
  const history = info?.sales_history ?? []
  return <section className="data-section">
    <label className="field-label">Product<select aria-label="Product" value={selected} onChange={event => setSelected(event.target.value)}><option value="">Choose a product</option>{products.map(product => <option key={product.id} value={product.id}>{product.name}{product.product_code ? ` · ${product.product_code}` : ''}</option>)}</select></label>
    {busy && !info && <p className="status-card">Loading product information…</p>}{error && <p role="alert" className="error-card">{error}</p>}
    {!busy && !selected && <p className="empty-card">No catalogue products found.</p>}
    {info && <>
      <div className="card-top"><div><h3>{info.name}{info.variant ? ` · ${info.variant}` : ''}</h3><p className="settings-description">{info.brand || 'Company not recorded'} · SKU: {info.product_code || '—'}</p></div><Badge tone={low ? 'amber' : 'green'}>{low ? 'Low stock' : 'In stock'}</Badge></div>
      <div className="stat-grid">
        <div className="stat-tile"><span>Total stock</span><b>{stock} {unit}</b></div>
        <div className="stat-tile"><span>Avg. purchase cost</span><b>{info.avg_purchase_cost == null ? 'Unknown' : money(Math.round(info.avg_purchase_cost * 100) / 100)}</b><small>per {unit}, stock on hand</small></div>
        <div className="stat-tile"><span>Selling price</span><b>{info.current_selling_price == null ? 'Unknown' : money(info.current_selling_price)}</b><small>{info.tax_rate == null ? 'GST rate not set' : `+ GST ${info.tax_rate}%`}</small></div>
        <div className="stat-tile"><span>Stock value</span><b>{money(info.stock_investment.known_cost_inr)}</b><small>at purchase cost</small></div>
      </div>
      <div className="section-tabs" role="tablist" aria-label="Product information">{tabs.map(name => <button key={name} role="tab" aria-selected={tab === name} aria-pressed={tab === name} onClick={() => setTab(name)}>{name}</button>)}</div>

      {tab === 'Overview' && <>
        <article className="data-card"><strong>Product information</strong><dl className="product-facts">{([['Company', info.brand || '—'], ['Category', info.category_name || 'Uncategorised'], ['SKU', info.product_code || '—'], ['Selling unit', unit], ['GST rate', info.tax_rate == null ? 'Not set' : `${info.tax_rate}%`], ['Low stock threshold', `${info.reorder_level} ${unit}`], ['Aliases', info.aliases.map(alias => alias.alias).join(', ') || 'None']] as const).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl></article>
        <article className="data-card"><strong>Sales of this product</strong>
          <PeriodPicker value={choice} onChange={setChoice} />
          <p className="settings-description">{pointLabel(info.start, 'day')} – {pointLabel(info.end, 'day')} · sold {info.sales.units_sold} {unit} for {money(info.sales.revenue)} · {info.sales.velocity_per_day.toFixed(2)} {unit}/day · {info.sales.days_of_stock == null ? 'stock cover unknown' : `${info.sales.days_of_stock.toFixed(1)} days of stock at this rate`}</p>
          {info.sales.units_sold === 0 ? <p className="empty-note">No completed sales of this product in this period.</p> : <>
            <h4>Units sold ({unit})</h4><LineChart title={`Units of ${info.name} sold`} unit={{ kind: 'count', label: unit }} granularity={info.granularity} points={info.sales_by_day.map(day => ({ date: day.date, value: day.units }))} />
            <h4>Sales value (₹, incl. GST)</h4><LineChart title={`Sales value of ${info.name}`} unit={{ kind: 'inr' }} granularity={info.granularity} points={info.sales_by_day.map(day => ({ date: day.date, value: day.revenue_inr }))} />
          </>}
          <p className="settings-description">Gross profit on units with a known cost: {money(info.sales.gross_profit_on_known_cost)} (not net profit).</p>
        </article>
        <article className="data-card"><strong>Stock by location ({unit})</strong><DotList label={`Stock by location for ${info.name}`} unit={{ kind: 'count', label: unit }} rows={info.locations.map(location => ({ name: location.name, value: location.quantity }))} /></article>
        <h4>Recent selling-price changes</h4>{!info.price_history.length ? <p className="empty-note">No price history.</p> : <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Date</th><th>Old price</th><th>New price</th><th>Source</th></tr></thead><tbody>{info.price_history.slice(0, 10).map((price, index) => <tr key={`${price.effective_at}-${index}`}><td>{new Date(price.effective_at).toLocaleDateString('en-IN')}</td><td>{price.old_price == null ? 'Initial' : money(price.old_price)}</td><td>{money(price.new_price)}</td><td>{price.source || 'Unknown'}</td></tr>)}</tbody></table></div>}
        <h4>Recent posted purchases</h4>{!info.purchase_history.length ? <p className="empty-note">No posted purchases.</p> : <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Date</th><th>Supplier</th><th>Bill</th><th>Received</th><th>Unit cost</th></tr></thead><tbody>{info.purchase_history.slice(0, 10).map((purchase, index) => <tr key={`${purchase.bill_id}-${index}`}><td>{purchase.bill_date}</td><td>{purchase.supplier}</td><td>{purchase.bill_number || '—'}</td><td>{purchase.received_quantity}/{purchase.quantity} {purchase.unit}</td><td>{money(purchase.unit_cost)}</td></tr>)}</tbody></table></div>}
      </>}

      {tab === 'Batches / Lots' && <>
        <DataButtons exports={[{ module: 'lots', label: 'lots' }]} />
        {!info.batches.length ? <p className="empty-note">No batches received yet.</p> : <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Batch / Lot</th><th>Location</th><th>Received</th><th>Supplier</th><th>Purchase cost</th><th>Received qty</th><th>In stock</th><th>Stock value</th><th>Expiry</th></tr></thead><tbody>{info.batches.map(batch => <tr key={batch.id}><td><strong>{batch.supplier_lot_number || 'No lot number'}</strong></td><td>{batch.location}</td><td>{new Date(batch.received_at).toLocaleDateString('en-IN')}</td><td>{batch.supplier || 'Unknown'}</td><td>{batch.unit_cost_snapshot == null ? 'Unknown' : money(batch.unit_cost_snapshot)}</td><td>{batch.received_quantity} {batch.unit}</td><td>{batch.remaining_quantity} {batch.unit}</td><td>{batch.unit_cost_snapshot == null ? '—' : money(Math.round(batch.unit_cost_snapshot * batch.remaining_quantity * 100) / 100)}</td><td>{batch.expiry_date ? <>{new Date(batch.expiry_date).toLocaleDateString('en-IN')}{soon(batch.expiry_date) && batch.remaining_quantity > 0 && <> <Badge tone="amber">Expires soon</Badge></>}</> : '—'}</td></tr>)}</tbody></table></div>}
        <ReceiveLot product={info} onSaved={() => setReload(n => n + 1)} />
      </>}

      {tab === 'Sales History' && <>
        <PeriodPicker value={choice} onChange={setChoice} />
        {!history.length ? <p className="empty-note">No completed sales recorded for this product in this period.</p> : <><div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Bill No.</th><th>Date</th><th>Customer</th><th>Type</th><th>Units sold</th><th>Unit price</th><th>GST</th><th>Line total</th></tr></thead><tbody>{history.slice((page - 1) * 15, page * 15).map(row => <tr key={`${row.bill_id}-${row.line_total}`}><td>{row.bill_number}</td><td>{new Date(row.bill_date).toLocaleDateString('en-IN')}</td><td>{row.customer ?? 'Walk-in'}</td><td>{row.bill_type === 'cash' ? 'Cash' : 'Credit'}</td><td>{row.quantity} {row.unit}</td><td>{money(row.unit_price)}</td><td>{money(row.tax)}</td><td><strong>{money(row.line_total)}</strong></td></tr>)}</tbody></table></div><Pagination total={history.length} page={page} pageSize={15} onPageChange={setPage} /></>}
      </>}
    </>}
  </section>
}

function ReceiveLot({ product, onSaved }: { product: ProductInformation; onSaved: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget; const data = new FormData(form)
    const qty = Number(data.get('qty'))
    if (!Number.isInteger(qty) || qty < 1) { setError('Enter a whole quantity above zero.'); return }
    setBusy(true); setError(''); setSaved('')
    try {
      await receiveStock(product.id, qty, data.get('location') as 'godown' | 'showcase', crypto.randomUUID(), {
        lot_number: String(data.get('lot') || '').trim() || null,
        unit_cost: data.get('cost') ? Number(data.get('cost')) : null,
        expiry_date: String(data.get('expiry') || '') || null,
      })
      form.reset(); setSaved(`Received ${qty} ${product.base_unit} of ${product.name}.`); onSaved()
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not receive this lot.') } finally { setBusy(false) }
  }
  return <form className="receive-form" onSubmit={e => void submit(e)}><h4>Receive a new lot</h4>
    <label>Lot / batch number<input name="lot" maxLength={100} placeholder="e.g. SM-2431" /></label>
    <label>Quantity ({product.base_unit})<input name="qty" type="number" min="1" step="1" required /></label>
    <label>Unit cost (₹)<input name="cost" type="number" min="0" step="0.01" /></label>
    <label>Expiry date (optional)<input name="expiry" type="date" /></label>
    <label>Location<select name="location" defaultValue="godown"><option value="godown">Godown</option><option value="showcase">Showcase</option></select></label>
    <button className="primary-action" disabled={busy}>{busy ? 'Saving…' : 'Receive lot'}</button>
    {error && <p className="error-card" role="alert">{error}</p>}{saved && <p className="success-card" role="status">{saved}</p>}
  </form>
}
