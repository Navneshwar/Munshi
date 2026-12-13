import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Billing from './Billing'
vi.mock('../components/DialogProvider', () => ({ useDialogs: () => ({ prompt: vi.fn(), confirm: vi.fn(), notify: vi.fn() }) }))

const mocks = vi.hoisted(() => ({ getItems: vi.fn(), getCustomers: vi.fn(), getBills: vi.fn(), createBill: vi.fn(), completeBill: vi.fn(), cancelBill: vi.fn(), getCustomerOutstanding: vi.fn() }))
vi.mock('../api', async importOriginal => ({
  ...await importOriginal<typeof import('../api')>(),
  getItems: mocks.getItems, getCustomers: mocks.getCustomers, getBills: mocks.getBills,
  createBill: mocks.createBill, completeBill: mocks.completeBill, cancelBill: mocks.cancelBill, getCustomerOutstanding: mocks.getCustomerOutstanding,
}))

const product = { id: 12, name: 'CPVC pipe', size: '3/4 inch', label: 'CPVC pipe 3/4 inch', unit: 'length', price_inr: 160, hsn_code: '391723', wholesale_price: 140, reorder_level: 4, supplier: null, showcase: 5, godown: 0, total: 5, low: false }
const unpriced = { ...product, id: 13, label: 'Teflon tape', price_inr: null, wholesale_price: null }
const line = { id: 1, item_id: 12, item_name: product.name, item_size: product.size, label: product.label, unit: product.unit, qty: 3, unit_price_inr: 160, amount_inr: 480 }
const draft = { id: 7, status: 'draft' as const, customer_id: null, customer: null, total_inr: 480, created_at: '2026-11-30T10:00:00', completed_at: null, lines: [line] }

async function startBillWithPipe() {
  render(<Billing />)
  fireEvent.click(await screen.findByRole('button', { name: /New Bill/ }))
  fireEvent.focus(screen.getByLabelText('Search products'))
  fireEvent.change(screen.getByLabelText('Search products'), { target: { value: 'cpvc' } })
  fireEvent.click(await screen.findByRole('button', { name: /CPVC pipe 3\/4 inch/ }))
}

describe('Billing workflow', () => {
  beforeEach(() => {
    mocks.getItems.mockReset().mockResolvedValue([product, unpriced]); mocks.getCustomers.mockReset().mockResolvedValue([]); mocks.getBills.mockReset().mockResolvedValue([])
    mocks.createBill.mockReset().mockResolvedValue(draft); mocks.completeBill.mockReset().mockResolvedValue({ ...draft, status: 'completed', completed_at: '2026-11-30T10:05:00' })
    mocks.cancelBill.mockReset().mockResolvedValue({ ...draft, status: 'cancelled' }); mocks.getCustomerOutstanding.mockReset()
  })

  it('saves nothing until the owner confirms, then creates and completes the bill', async () => {
    await startBillWithPipe()
    fireEvent.change(screen.getByLabelText('Quantity for CPVC pipe 3/4 inch'), { target: { value: '3' } })
    expect(screen.getAllByText('₹480').length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: 'Complete bill' }))

    expect(await screen.findByText('Confirm bill')).toBeTruthy()
    expect(mocks.createBill).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Confirm & complete' }))
    expect(await screen.findByText('Bill #7 completed')).toBeTruthy()
    expect(mocks.createBill.mock.calls[0][0].lines).toEqual([{ item_id: 12, qty: 3, price_tier: 'retail', tax_percent: 0 }])
    expect(mocks.completeBill).toHaveBeenCalledWith(7)
  })

  it('goes back from the confirmation without saving anything', async () => {
    await startBillWithPipe()
    fireEvent.click(screen.getByRole('button', { name: 'Complete bill' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Back to edit' }))
    expect(screen.getByLabelText('Quantity for CPVC pipe 3/4 inch')).toBeTruthy()
    expect(mocks.createBill).not.toHaveBeenCalled()
  })

  it('uses wholesale pricing and saves the chosen GST override', async () => {
    mocks.getItems.mockResolvedValueOnce([{ ...product, price_inr: null }])
    await startBillWithPipe()
    fireEvent.change(screen.getByLabelText('Price type for CPVC pipe 3/4 inch'), { target: { value: 'wholesale' } })
    fireEvent.change(screen.getByLabelText('GST for CPVC pipe 3/4 inch'), { target: { value: '18' } })
    expect(screen.getByText('₹165.20')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Complete bill' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm & complete' }))
    await waitFor(() => expect(mocks.createBill).toHaveBeenCalled())
    expect(mocks.createBill.mock.calls[0][0].lines).toEqual([{ item_id: 12, qty: 1, price_tier: 'wholesale', tax_percent: 18 }])
  })

  it('blocks products without a six-digit HSN before saving', async () => {
    mocks.getItems.mockResolvedValueOnce([{ ...product, hsn_code: null }])
    await startBillWithPipe()
    fireEvent.click(screen.getByRole('button', { name: 'Complete bill' }))
    expect((await screen.findByRole('alert')).textContent).toContain('six-digit HSN')
    expect(mocks.createBill).not.toHaveBeenCalled()
  })

  it('blocks a quantity above showcase stock', async () => {
    await startBillWithPipe()
    fireEvent.change(screen.getByLabelText('Quantity for CPVC pipe 3/4 inch'), { target: { value: '9' } })
    fireEvent.click(screen.getByRole('button', { name: 'Complete bill' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Only 5')
    expect(mocks.createBill).not.toHaveBeenCalled()
  })

  it('cancels the saved draft when completion fails', async () => {
    mocks.completeBill.mockRejectedValueOnce(new Error('Not enough showcase stock'))
    await startBillWithPipe()
    fireEvent.click(screen.getByRole('button', { name: 'Complete bill' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm & complete' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Not enough showcase stock')
    await waitFor(() => expect(mocks.cancelBill).toHaveBeenCalledWith(7))
  })

  it('shows backend draft errors without completing a bill', async () => {
    mocks.createBill.mockRejectedValueOnce(new Error('Not enough showcase stock'))
    await startBillWithPipe()
    fireEvent.click(screen.getByRole('button', { name: 'Complete bill' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm & complete' }))

    expect((await screen.findByRole('alert')).textContent).toContain('Not enough showcase stock')
    expect(mocks.completeBill).not.toHaveBeenCalled()
  })

  it('keeps Credit bill clickable and asks for a customer instead of hanging', async () => {
    render(<Billing />)
    fireEvent.click(await screen.findByRole('button', { name: /New Bill/ }))
    const credit = screen.getByRole('button', { name: 'Credit bill' })
    expect((credit as HTMLButtonElement).disabled).toBe(false)
    fireEvent.click(credit)
    expect(credit.getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByText(/a credit bill needs someone to owe the amount/)).toBeTruthy()
  })

  it('does not let an item with an unknown price be added', async () => {
    render(<Billing />)
    fireEvent.click(await screen.findByRole('button', { name: /New Bill/ }))
    fireEvent.focus(screen.getByLabelText('Search products'))
    fireEvent.change(screen.getByLabelText('Search products'), { target: { value: 'teflon' } })
    expect((await screen.findByRole('button', { name: /Teflon tape/ }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('shows the saved GST percentage and calculated amount on bill lines', async () => {
    mocks.getBills.mockResolvedValueOnce([{ ...draft, status: 'completed', tax_total: 28.8, lines: [{ ...line, tax: 28.8, tax_rate_snapshot: 18 }] }])
    render(<Billing />)
    fireEvent.click(await screen.findByRole('button', { name: 'View bill 7' }))
    expect(await screen.findByText('18%')).toBeTruthy()
    expect(screen.getByText('GST amount')).toBeTruthy()
    expect(screen.getAllByText('₹28.80').length).toBeGreaterThan(0)
  })

  it('shows bills in a searchable table and opens a bill', async () => {
    mocks.getBills.mockResolvedValueOnce([{ ...draft, status: 'completed', completed_at: '2026-11-30T10:05:00Z' }])
    render(<Billing />)
    const table = await screen.findByRole('table', { name: 'Bill history' })
    expect(table.textContent).toContain('Walk-in')
    expect(table.textContent).toContain('480')
    fireEvent.click(screen.getByRole('button', { name: 'View bill 7' }))
    expect(await screen.findByText('Bill #7')).toBeTruthy()
  })
})
