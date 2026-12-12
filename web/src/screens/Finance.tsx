import { useEffect, useState, type FormEvent } from 'react'
import { createFinanceEntry, getFinanceLedger, getFinanceSummary, setOpeningCapital, type FinanceLedgerEntry, type FinanceSummary } from '../api'
import { useDialogs } from '../components/DialogProvider'
import { money } from '../components/ui'

function currentMonth() {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
}

function localNow() {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}

export default function Finance() {
  const { confirm, notify } = useDialogs()
  const [period, setPeriod] = useState(currentMonth())
  const [allTime, setAllTime] = useState(true)
  const [summary, setSummary] = useState<FinanceSummary | null>(null)
  const [entries, setEntries] = useState<FinanceLedgerEntry[]>([])
  const [entryType, setEntryType] = useState<'contribution' | 'withdrawal' | 'expense'>('expense')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  async function refresh() {
    const [year, month] = period.split('-').map(Number)
    setBusy(true); setError('')
    try {
      const [finance, ledger] = await Promise.all([getFinanceSummary(year, month, allTime), getFinanceLedger()])
      setSummary(finance); setEntries(ledger)
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load business finance.') }
    finally { setBusy(false) }
  }
  useEffect(() => { void refresh() }, [period, allTime])

  async function saveOpening(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const amount = Number(form.get('amount'))
    const approved = await confirm({ title: 'Set opening business capital?', message: `Start the capital ledger at ${money(amount)}. This starting amount can only be set once.`, confirmLabel: 'Set opening capital' })
    if (!approved) return
    setBusy(true); setError(''); setNotice('')
    try {
      await setOpeningCapital(amount, new Date(String(form.get('occurred_at'))).toISOString())
      setNotice('Opening capital set. Customer receipts and supplier payments will update the running capital balance.')
      notify('Opening capital set.')
      await refresh()
    } catch (e) { const message = e instanceof Error ? e.message : 'Could not set opening capital.'; setError(message); notify(message, 'error') }
    finally { setBusy(false) }
  }

  async function saveEntry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const amount = Number(form.get('amount'))
    const reason = String(form.get('reason') || '').trim()
    if (!Number.isFinite(amount) || amount <= 0 || !reason) { setError('Enter an amount and describe this entry.'); return }
    const label = entryType === 'contribution' ? 'Add owner funds?' : entryType === 'withdrawal' ? 'Withdraw owner funds?' : 'Record business expense?'
    const approved = await confirm({ title: label, message: `${entryType === 'contribution' ? 'Add' : 'Subtract'} ${money(amount)} from business capital? ${reason}`, confirmLabel: 'Record entry' })
    if (!approved) return
    setBusy(true); setError(''); setNotice('')
    try {
      await createFinanceEntry({ entry_type: entryType, amount, reason, category: String(form.get('category') || '') || undefined,
        occurred_at: new Date(String(form.get('occurred_at'))).toISOString() })
      setNotice(entryType === 'expense' ? 'Expense recorded and included in the profit/loss report.' : 'Capital entry recorded.')
      notify('Finance entry recorded.')
      formElement.reset()
      await refresh()
    } catch (e) { const message = e instanceof Error ? e.message : 'Could not record this entry.'; setError(message); notify(message, 'error') }
    finally { setBusy(false) }
  }

  return <section className="data-screen"><div className="screen-heading"><div><span className="eyebrow">SHOP OPERATIONS</span><h2>Capital &amp; P&amp;L</h2></div></div><section className="data-section">
    <div className="card-top"><div><h3>Business capital &amp; profit/loss</h3><p className="settings-description">Track the cash the business started with, money in and out, expenses and profit.</p></div><button className="refresh" disabled={busy} onClick={() => void refresh()}>Refresh</button></div>
    {error && <p className="error-card" role="alert">{error}</p>}{notice && <p className="success-card" role="status">{notice}</p>}
    {summary && !summary.opening_set && <article className="data-card"><h4>Set up your starting capital</h4><p>Enter the money available to run the business when you begin using Munshi. This is a cash-capital simulation, not a bank connection.</p><form className="receive-form" onSubmit={event => void saveOpening(event)}><label>Starting capital (₹)<input name="amount" type="number" min="0" step="0.01" required defaultValue="0"/></label><label>Starting date and time<input name="occurred_at" type="datetime-local" required defaultValue={localNow()}/></label><button className="primary-action" disabled={busy}>Set starting capital</button></form></article>}
    {summary?.opening_set && <>
      <div className="section-tabs" aria-label="Profit and loss period"><button type="button" aria-pressed={allTime} onClick={() => setAllTime(true)}>Since starting capital</button><button type="button" aria-pressed={!allTime} onClick={() => setAllTime(false)}>Choose month</button></div>
      {!allTime && <label className="field-label">Profit/loss month<input type="month" value={period} onChange={event => setPeriod(event.target.value)}/></label>}
      <div className="stat-grid"><div className="stat-tile"><span>Current capital</span><b>{money(summary.capital_balance)}</b><small>Starting capital + recorded money in − money out</small></div><div className="stat-tile"><span>{allTime ? 'Overall profit / loss' : 'Profit / loss this month'}</span><b className={summary.profit_on_known_costs >= 0 ? 'finance-positive' : 'finance-negative'}>{money(summary.profit_on_known_costs)}</b><small>{summary.profit_is_incomplete ? 'Incomplete: some sold stock has no recorded cost' : 'Sales before tax − known cost of goods − expenses'}</small></div><div className="stat-tile"><span>Sales before tax</span><b>{money(summary.sales_before_tax)}</b><small>Tax collected separately: {money(summary.sales_tax)}</small></div><div className="stat-tile"><span>Cost of goods sold</span><b>{money(summary.known_cost_of_goods_sold)}</b><small>{summary.unknown_cost_sold_quantity} sold units have unknown cost</small></div><div className="stat-tile"><span>Business expenses</span><b>{money(summary.expenses)}</b><small>Entered expenses for this period</small></div></div>
      <article className="data-card"><h4>Record money in or out</h4><p className="settings-description">Customer receipts and supplier payments are already included automatically. Use these entries for owner funding, withdrawals, and other business expenses.</p><div className="section-tabs" aria-label="Capital entry type"><button type="button" aria-pressed={entryType === 'expense'} onClick={() => setEntryType('expense')}>Expense</button><button type="button" aria-pressed={entryType === 'contribution'} onClick={() => setEntryType('contribution')}>Add owner funds</button><button type="button" aria-pressed={entryType === 'withdrawal'} onClick={() => setEntryType('withdrawal')}>Withdraw funds</button></div><form className="receive-form" onSubmit={event => void saveEntry(event)}><label>Amount (₹)<input name="amount" type="number" min="0.01" step="0.01" required/></label><label>{entryType === 'expense' ? 'Expense category' : 'Category'}<select name="category"><option value="">Choose or leave uncategorized</option>{(entryType === 'expense' ? ['Rent', 'Utilities', 'Transport', 'Wages', 'Supplies', 'Other'] : ['Owner funds', 'Owner withdrawal', 'Other']).map(category => <option key={category}>{category}</option>)}</select></label><label>Description<input name="reason" maxLength={500} required placeholder={entryType === 'expense' ? 'What was this expense for?' : 'Describe this capital movement'}/></label><label>Date and time<input name="occurred_at" type="datetime-local" required defaultValue={localNow()}/></label><button className="primary-action" disabled={busy}>Record {entryType === 'expense' ? 'expense' : entryType === 'contribution' ? 'funds added' : 'withdrawal'}</button></form></article>
      <div className="card-top"><h4>Capital and payment ledger</h4><span>Inflows {money(summary.cash_inflows)} · Outflows {money(summary.cash_outflows)}</span></div>
      {!entries.length ? <p className="empty-note">No capital movements recorded yet.</p> : <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr><th>Date</th><th>Entry</th><th>Category / method</th><th>In</th><th>Out</th></tr></thead><tbody>{entries.map(entry => <tr key={`${entry.id}-${entry.entry_type}`}><td>{new Date(entry.occurred_at).toLocaleString('en-IN')}</td><td>{entry.description}</td><td>{entry.category || entry.entry_type.replaceAll('_', ' ')}</td><td>{entry.direction === 'in' ? money(entry.amount) : '—'}</td><td>{entry.direction === 'out' ? money(entry.amount) : '—'}</td></tr>)}</tbody></table></div>}
      <p className="settings-description">Profit/loss uses posted sales before tax and recorded batch costs. It is marked incomplete when sold stock has unknown cost. The capital balance is a running simulation based on the entries recorded in Munshi; it is not synced with a bank account.</p>
    </>}
  </section></section>
}
