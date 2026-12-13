import { useEffect, useState } from 'react'
import { getBalances, type Balances } from '../api'
import { money } from './ui'
import { Tally } from './motion'

// Total receivables (customers owe the shop) and payables (the shop owes suppliers).
export function BalanceTiles({ balances, onOpen, tally = false }: { balances: Balances; onOpen?: (kind: 'customer' | 'supplier') => void; tally?: boolean }) {
  const figure = (value: number) => tally ? <Tally value={value} format={money} /> : money(value)
  const receivables = <><span>Total receivables</span><strong>{figure(balances.total_receivable_inr)}</strong><small>{balances.customers.length} customer{balances.customers.length === 1 ? '' : 's'} owe the shop{onOpen ? ' · View customer balances' : ''}</small></>
  const payables = <><span>Total payables</span><strong>{figure(balances.total_payable_inr)}</strong><small>owed to {balances.suppliers.length} supplier{balances.suppliers.length === 1 ? '' : 's'}{onOpen ? ' · View supplier balances' : ''}</small></>
  return <div className="balance-tiles">
    {onOpen ? <button type="button" className="balance-tile receivable actionable" onClick={() => onOpen('customer')} aria-label={`View customer receivables, ${money(balances.total_receivable_inr)}`}>{receivables}</button> : <div className="balance-tile receivable">{receivables}</div>}
    {onOpen ? <button type="button" className="balance-tile payable actionable" onClick={() => onOpen('supplier')} aria-label={`View supplier payables, ${money(balances.total_payable_inr)}`}>{payables}</button> : <div className="balance-tile payable">{payables}</div>}
  </div>
}

// Loads its own data so any screen can drop it in.
export default function Balance({ onOpen, tally = false, collectionReminder = false, ownerWhatsapp = '' }: { onOpen?: (kind: 'customer' | 'supplier') => void; tally?: boolean; collectionReminder?: boolean; ownerWhatsapp?: string }) {
  const [balances, setBalances] = useState<Balances | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { getBalances().then(setBalances).catch(reason => setError(reason instanceof Error ? reason.message : 'Balances are unavailable.')) }, [])
  if (error) return <p className="error-card" role="alert">{error}</p>
  if (!balances) return <p className="status-card">Loading receivables and payables…</p>
  const message = `Payment collection reminder · ${new Date().toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' })}\nCollect ${money(balances.total_receivable_inr)} from ${balances.customers.length} customers.\n${balances.customers.map(customer => `${customer.name}: ${money(customer.outstanding)} (${customer.open_bills} open bills)`).join('\n')}`
  return <><BalanceTiles balances={balances} onOpen={onOpen} tally={tally} />{collectionReminder && balances.customers.length > 0 && <aside className="mb-5 rounded-xl border border-line bg-mint p-4" aria-label="Payment collection reminder"><strong>Start-of-day payment collection</strong><p>{money(balances.total_receivable_inr)} is waiting to be collected from {balances.customers.length} customers.</p><div className="row-actions"><button className="small-action" onClick={() => onOpen?.('customer')}>Review customers & collect payments</button>{ownerWhatsapp && <a className="small-action" href={`https://wa.me/${ownerWhatsapp}?text=${encodeURIComponent(message)}`} target="_blank" rel="noreferrer">Send reminder to my WhatsApp</a>}</div><small>Shown whenever you open the dashboard while payments remain outstanding.</small></aside>}</>
}
