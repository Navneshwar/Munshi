import { useEffect, useState } from 'react'
import { getBills, getCustomers, getPayments, getPurchases, getSuppliers, type Bill, type CustomerProfile, type Payment, type PurchaseBill, type RecordId, type SupplierProfile } from '../api'
import Pagination from '../components/Pagination'

type Filter = 'all' | 'sales' | 'purchases' | 'payments'
type Row = { id: string; group: Exclude<Filter, 'all'>; date: string; type: string; reference: string; party: string; amount: number; status: string; detail: string }
const filters: { id: Filter; label: string }[] = [
  { id: 'all', label: 'All activity' }, { id: 'sales', label: 'Sales' }, { id: 'purchases', label: 'Purchases' }, { id: 'payments', label: 'Payments' },
]

export default function Transactions() {
  const [rows, setRows] = useState<Row[]>([])
  const [filter, setFilter] = useState<Filter>('all')
  const [page, setPage] = useState(1)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  async function refresh() {
    setBusy(true); setError('')
    try {
      const [bills, purchases, payments, customers, suppliers] = await Promise.all([
        getBills(), getPurchases(), getPayments(), getCustomers(), getSuppliers(),
      ])
      setRows(buildRows(bills, purchases, payments, customers, suppliers))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not load transactions.')
    } finally { setBusy(false) }
  }
  useEffect(() => { void refresh() }, [])

  const visibleRows = rows.filter(row => filter === 'all' || row.group === filter)
  const pageSize = 10
  const currentPage = Math.min(page, Math.max(1, Math.ceil(visibleRows.length / pageSize)))
  const pageRows = visibleRows.slice((currentPage - 1) * pageSize, currentPage * pageSize)
  return <section className="data-screen transaction-screen">
    <div className="screen-heading"><div><span className="eyebrow">SHOP ACTIVITY</span><h2>Transactions</h2><p>Sales, purchases and recorded payments.</p></div><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div>
    <div className="section-tabs transaction-tabs" aria-label="Transaction type">{filters.map(option => <button key={option.id} aria-pressed={filter === option.id} onClick={() => { setFilter(option.id); setPage(1) }}>{option.label}{option.id === 'all' ? ` (${rows.length})` : ` (${rows.filter(row => row.group === option.id).length})`}</button>)}</div>
    {busy && rows.length === 0 && <p className="status-card">Loading transactions…</p>}
    {error && <div className="error-card" role="alert">{error} <button onClick={() => void refresh()}>Try again</button></div>}
    {!busy && !error && visibleRows.length === 0 && <p className="empty-card">No {filter === 'all' ? '' : `${filter} `}transactions recorded.</p>}
    {visibleRows.length > 0 && <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Date</th><th>Type</th><th>Reference</th><th>Party</th><th>Amount</th><th>Status</th></tr></thead><tbody>{pageRows.map(row => <tr key={row.id}><td>{formatDate(row.date)}</td><td><strong>{row.type}</strong><small>{row.detail}</small></td><td>{row.reference}</td><td>{row.party}</td><td>₹{row.amount.toLocaleString('en-IN', { maximumFractionDigits: 2 })}</td><td><span className="transaction-status">{row.status}</span></td></tr>)}</tbody></table></div>}
    {visibleRows.length > 0 && <div className="transaction-cards">{pageRows.map(row => <article className="data-card" key={row.id}><div className="card-top"><strong>{row.type}</strong><span className="transaction-status">{row.status}</span></div><p>{row.party} · {row.reference}</p><div className="card-top"><span>{formatDate(row.date)} · {row.detail}</span><strong>₹{row.amount.toLocaleString('en-IN', { maximumFractionDigits: 2 })}</strong></div></article>)}</div>}
    <Pagination total={visibleRows.length} page={currentPage} pageSize={pageSize} onPageChange={setPage} />
  </section>
}

function buildRows(bills: Bill[], purchases: PurchaseBill[], payments: Payment[], customers: CustomerProfile[], suppliers: SupplierProfile[]): Row[] {
  const customerNames = new Map(customers.map(customer => [String(customer.id), customer.name]))
  const supplierNames = new Map(suppliers.map(supplier => [String(supplier.id), supplier.name]))
  const sales: Row[] = bills.map(bill => ({
    id: `sale-${bill.id}`, group: 'sales', date: bill.completed_at ?? bill.created_at, type: 'Sale', reference: `Bill ${bill.id}`,
    party: bill.customer || 'Walk-in customer', amount: bill.total_inr, status: titleCase(bill.status), detail: `${bill.lines.length} ${bill.lines.length === 1 ? 'line' : 'lines'}`,
  }))
  const purchasesRows: Row[] = purchases.map(purchase => ({
    id: `purchase-${purchase.id}`, group: 'purchases', date: purchase.bill_date, type: 'Purchase', reference: purchase.bill_number || `Bill ${purchase.id}`,
    party: supplierNames.get(String(purchase.supplier_id)) || `Supplier ${purchase.supplier_id}`, amount: purchase.grand_total,
    status: titleCase(purchase.status), detail: `${purchase.lines.length} ${purchase.lines.length === 1 ? 'line' : 'lines'}`,
  }))
  const paymentRows: Row[] = payments.map(payment => {
    const isReceipt = payment.direction === 'in'
    const partyId: RecordId | null = payment.counterparty_type === 'customer' ? payment.customer_id : payment.supplier_id
    const names = payment.counterparty_type === 'customer' ? customerNames : supplierNames
    return {
      id: `payment-${payment.id}`, group: 'payments', date: payment.paid_at, type: isReceipt ? 'Receipt' : 'Supplier payment',
      reference: payment.reference || `Payment ${payment.id}`, party: (partyId == null ? undefined : names.get(String(partyId))) || (payment.counterparty_type === 'customer' ? 'Customer' : 'Supplier'),
      amount: payment.amount, status: titleCase(payment.status), detail: payment.method,
    }
  })
  return [...sales, ...purchasesRows, ...paymentRows].sort((left, right) => timestamp(right.date) - timestamp(left.date))
}

function timestamp(value: string) {
  const time = new Date(value).getTime()
  return Number.isFinite(time) ? time : 0
}

function formatDate(value: string) {
  if (!timestamp(value)) return 'Date unavailable'
  return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(new Date(value))
}

function titleCase(value: string) { return value.charAt(0).toUpperCase() + value.slice(1) }
