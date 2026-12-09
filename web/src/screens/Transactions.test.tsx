import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Transactions from './Transactions'

const mocks = vi.hoisted(() => ({ getBills: vi.fn(), getPurchases: vi.fn(), getPayments: vi.fn(), getCustomers: vi.fn(), getSuppliers: vi.fn() }))
vi.mock('../api', async importOriginal => ({
  ...await importOriginal<typeof import('../api')>(),
  getBills: mocks.getBills, getPurchases: mocks.getPurchases, getPayments: mocks.getPayments,
  getCustomers: mocks.getCustomers, getSuppliers: mocks.getSuppliers,
}))

describe('Transactions view', () => {
  beforeEach(() => {
    mocks.getBills.mockReset().mockResolvedValue([{ id: 'sale-1', status: 'completed', customer_id: 'customer-1', customer: 'Kumar', total_inr: 480, created_at: '2026-12-10T10:00:00Z', completed_at: '2026-12-10T10:02:00Z', lines: [{}, {}] }])
    mocks.getPurchases.mockReset().mockResolvedValue([{ id: 'purchase-1', supplier_id: 'supplier-1', bill_number: 'SUP-42', bill_date: '2026-12-09', due_date: null, status: 'posted', subtotal: 900, discount_total: 0, tax_total: 0, grand_total: 900, lines: [{}] }])
    mocks.getPayments.mockReset().mockResolvedValue([{ id: 'payment-1', counterparty_type: 'customer', customer_id: 'customer-1', supplier_id: null, direction: 'in', amount: 200, method: 'UPI', paid_at: '2026-12-10T09:00:00Z', reference: 'UPI 82', status: 'posted', allocated_amount: 200, unallocated_amount: 0 }])
    mocks.getCustomers.mockReset().mockResolvedValue([{ id: 'customer-1', name: 'Kumar', phone: null, requests: [] }])
    mocks.getSuppliers.mockReset().mockResolvedValue([{ id: 'supplier-1', name: 'Ravi Traders', whatsapp: null, items: [] }])
  })

  it('shows real sales, purchases and payments and filters them by type', async () => {
    render(<Transactions />)
    expect(await screen.findByText('Bill sale-1')).toBeTruthy()
    expect(screen.getByText('SUP-42')).toBeTruthy()
    expect(screen.getByText('UPI 82')).toBeTruthy()
    expect(screen.getByText('Ravi Traders')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Sales (1)' }))
    expect(screen.getByText('Kumar')).toBeTruthy()
    expect(screen.queryByText('SUP-42')).toBeNull()
    await waitFor(() => expect(mocks.getBills).toHaveBeenCalledOnce())
  })
})
