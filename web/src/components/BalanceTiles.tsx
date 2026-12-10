import { useEffect, useState } from 'react'
import { getBalances, type Balances } from '../api'
import { money } from './ui'

// Total receivables (customers owe the shop) and payables (the shop owes suppliers).
export function BalanceTiles({ balances }: { balances: Balances }) {
  return <div className="balance-tiles">
    <div className="balance-tile receivable"><span>Total receivables</span><strong>{money(balances.total_receivable_inr)}</strong><small>{balances.customers.length} customer{balances.customers.length === 1 ? '' : 's'} owe the shop</small></div>
    <div className="balance-tile payable"><span>Total payables</span><strong>{money(balances.total_payable_inr)}</strong><small>owed to {balances.suppliers.length} supplier{balances.suppliers.length === 1 ? '' : 's'}</small></div>
  </div>
}

// Loads its own data so any screen can drop it in.
export default function Balance() {
  const [balances, setBalances] = useState<Balances | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { getBalances().then(setBalances).catch(reason => setError(reason instanceof Error ? reason.message : 'Balances are unavailable.')) }, [])
  if (error) return <p className="error-card" role="alert">{error}</p>
  return balances ? <BalanceTiles balances={balances} /> : <p className="status-card">Loading receivables and payables…</p>
}
