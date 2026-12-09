import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Billing from './Billing'

const mocks = vi.hoisted(() => ({ getItems: vi.fn(), getCustomers: vi.fn(), getBills: vi.fn(), createBill: vi.fn(), completeBill: vi.fn(), cancelBill: vi.fn() }))
vi.mock('../api', async importOriginal => ({
  ...await importOriginal<typeof import('../api')>(),
  getItems: mocks.getItems, getCustomers: mocks.getCustomers, getBills: mocks.getBills,
  createBill: mocks.createBill, completeBill: mocks.completeBill, cancelBill: mocks.cancelBill,
}))

const product = { id: 12, name: 'CPVC pipe', size: '3/4 inch', label: 'CPVC pipe 3/4 inch', unit: 'length', price_inr: 160, reorder_level: 4, supplier: null, showcase: 5, godown: 0, total: 5, low: false }
const line = { id: 1, item_id: 12, item_name: product.name, item_size: product.size, label: product.label, unit: product.unit, qty: 3, unit_price_inr: 160, amount_inr: 480 }
const draft = { id: 7, status: 'draft' as const, customer_id: null, customer: null, total_inr: 480, created_at: '2026-11-30T10:00:00', completed_at: null, lines: [line] }

describe('Billing workflow', () => {
  beforeEach(() => {
    mocks.getItems.mockReset().mockResolvedValue([product]); mocks.getCustomers.mockReset().mockResolvedValue([]); mocks.getBills.mockReset().mockResolvedValue([])
    mocks.createBill.mockReset().mockResolvedValue(draft); mocks.completeBill.mockReset().mockResolvedValue({ ...draft, status: 'completed', completed_at: '2026-11-30T10:05:00' })
    mocks.cancelBill.mockReset().mockResolvedValue({ ...draft, status: 'cancelled' })
  })

  it('saves a backend draft and completes only after explicit confirmation', async () => {
    render(<Billing />)
    await screen.findByRole('option', { name: /CPVC pipe 3\/4 inch/ })
    fireEvent.change(screen.getByLabelText('Search products'), { target: { value: '12' } })
    fireEvent.change(screen.getByLabelText('Product'), { target: { value: '12' } })
    fireEvent.change(screen.getByLabelText('Qty'), { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add line' }))
    fireEvent.change(screen.getByLabelText('Quantity for CPVC pipe 3/4 inch'), { target: { value: '3' } })
    fireEvent.click(screen.getByRole('button', { name: 'Review bill' }))

    await waitFor(() => expect(mocks.createBill).toHaveBeenCalledOnce())
    expect(await screen.findByText('Review saved draft #7')).toBeTruthy()
    expect(mocks.completeBill).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Complete bill' }))
    expect(await screen.findByText('Completed bill #7')).toBeTruthy()
    expect(mocks.completeBill).toHaveBeenCalledWith(7)
  })

  it('goes back from the draft to edit the same lines', async () => {
    render(<Billing />)
    await screen.findByRole('option', { name: /CPVC pipe 3\/4 inch/ })
    fireEvent.change(screen.getByLabelText('Product'), { target: { value: '12' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add line' }))
    fireEvent.click(screen.getByRole('button', { name: 'Review bill' }))
    expect(await screen.findByText(/Draft #7 is ready/)).toBeTruthy()

    vi.spyOn(window, 'confirm').mockReturnValue(true)
    fireEvent.click(screen.getByRole('button', { name: 'Cancel draft and edit' }))
    await waitFor(() => expect(mocks.cancelBill).toHaveBeenCalledWith(7))
    expect(screen.getByLabelText('Quantity for CPVC pipe 3/4 inch')).toBeTruthy()
    expect(mocks.completeBill).not.toHaveBeenCalled()
  })

  it('shows backend draft errors without completing a bill', async () => {
    mocks.createBill.mockRejectedValueOnce(new Error('Price is not set for item'))
    render(<Billing />)
    await screen.findByRole('option', { name: /CPVC pipe 3\/4 inch/ })
    fireEvent.change(screen.getByLabelText('Product'), { target: { value: '12' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add line' }))
    fireEvent.click(screen.getByRole('button', { name: 'Review bill' }))

    expect((await screen.findByRole('alert')).textContent).toContain('Price is not set')
    expect(mocks.completeBill).not.toHaveBeenCalled()
  })

  it('shows completed bills in a searchable screen-reader friendly table', async () => {
    mocks.getBills.mockResolvedValueOnce([{ ...draft, status: 'completed', completed_at: '2026-11-30T10:05:00Z' }])
    render(<Billing />)
    const table = await screen.findByRole('table', { name: 'Completed bill history' })
    expect(table.textContent).toContain('Walk-in')
    expect(table.textContent).toContain('480')
    fireEvent.click(screen.getByRole('button', { name: 'View bill' }))
    expect(await screen.findByText('Completed bill #7')).toBeTruthy()
  })
})
