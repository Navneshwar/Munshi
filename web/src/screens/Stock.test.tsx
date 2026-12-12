import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Stock from './Stock'

const mocks = vi.hoisted(() => ({ getItems: vi.fn(), getInventory: vi.fn(), getInventoryAttention: vi.fn(), getMovements: vi.fn(), getSuppliers: vi.fn(), receiveStock: vi.fn() }))

vi.mock('../components/DialogProvider', () => ({ useDialogs: () => ({ confirm: vi.fn().mockResolvedValue(true), prompt: vi.fn(), notify: vi.fn() }) }))

vi.mock('../api', () => ({
  getItems: mocks.getItems,
  getInventory: mocks.getInventory,
  getInventoryAttention: mocks.getInventoryAttention,
  getMovements: mocks.getMovements,
  getSuppliers: mocks.getSuppliers,
  receiveStock: mocks.receiveStock,
  parseApiDate: (value: string) => new Date(/(?:[zZ]|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`),
}))

describe('Stock receiving', () => {
  beforeEach(() => {
    mocks.getItems.mockReset()
    mocks.getInventory.mockReset()
    mocks.getInventoryAttention.mockReset().mockResolvedValue([])
    mocks.getMovements.mockReset().mockResolvedValue([])
    mocks.getSuppliers.mockReset().mockResolvedValue([])
    mocks.receiveStock.mockReset()
    mocks.getItems.mockResolvedValue([{
      id: 11, name: 'Truck air filter', size: null, label: 'Truck air filter', unit: 'pcs', price_inr: 850,
      reorder_level: 4, supplier: 'Kumar', showcase: 0, godown: 0, total: 0, low: true,
    }])
    mocks.getInventory.mockResolvedValue([{
      id: 11, name: 'Truck air filter', size: null, label: 'Truck air filter', unit: 'pcs', price_inr: 850,
      reorder_level: 4, supplier: 'Kumar', showcase: 0, godown: 0, total: 0, low: true,
    }])
    mocks.receiveStock.mockResolvedValue({
      item_id: 11,
      balances: { showcase: 0, godown: 4, total: 4 },
      callbacks: [{ id: 2, customer: 'Murugan', customer_phone: null, item_id: 11, item: 'Truck air filter', size: null,
        count: 1, value_inr: 850, status: 'arrived', created_at: '', arrived_at: '', called_at: null,
        reply_ta: 'Murugan kettha Truck air filter vandhuduchu. Call pannunga.', reply_en: 'The requested filter has arrived. Please call.' }],
    })
  })

  it('posts the selected item and shows returned callback information', async () => {
    render(<Stock onPurchase={vi.fn()} />)
    await screen.findAllByRole('option', { name: /Truck air filter/ })
    fireEvent.change(screen.getAllByLabelText('Item')[0], { target: { value: '11' } })
    fireEvent.change(screen.getAllByLabelText('Quantity')[0], { target: { value: '4' } })
    fireEvent.click(screen.getByRole('button', { name: 'Receive stock' }))

    await waitFor(() => expect(mocks.receiveStock).toHaveBeenCalledWith('11', 4, 'godown', expect.any(String), { unit_cost: null, expiry_date: null }))
    expect(await screen.findByText(/Customers to call/)).toBeTruthy()
    expect(screen.getByText(/The requested filter has arrived\. Please call\./)).toBeTruthy()
  })

  it('shows a receive error without losing inventory', async () => {
    mocks.receiveStock.mockRejectedValueOnce(new Error('Invalid quantity'))
    render(<Stock onPurchase={vi.fn()} />)
    await screen.findAllByRole('option', { name: /Truck air filter/ })
    fireEvent.change(screen.getAllByLabelText('Item')[0], { target: { value: '11' } })
    fireEvent.change(screen.getAllByLabelText('Quantity')[0], { target: { value: '4' } })
    fireEvent.click(screen.getByRole('button', { name: 'Receive stock' }))

    expect((await screen.findByRole('alert')).textContent).toContain('Invalid quantity')
    expect(screen.getAllByRole('option', { name: /Truck air filter/ }).length).toBeGreaterThan(0)
  })

  it('explains both stock actions beside their aligned forms', async () => {
    render(<Stock onPurchase={vi.fn()} />)
    expect(await screen.findByText(/Each recorded arrival gets its own internal lot/)).toBeTruthy()
    expect(screen.getByText('Move stock between the showcase and godown.')).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Receive stock' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Move between locations' })).toBeTruthy()
  })
})

describe('Stock overview', () => {
  it('renders stock movement timestamps that already include a timezone offset', async () => {
    mocks.getMovements.mockResolvedValueOnce([{ id: 1, item_id: 11, item: 'Truck air filter', from: null, to: 'godown', qty: 4, reason: 'receive', created_at: '2026-12-09T10:00:00+00:00' }])
    render(<Stock onPurchase={vi.fn()} />)
    expect((await screen.findByText('receive')).closest('tr')?.textContent).toContain('Truck air filter')
    expect(screen.queryByText(/Invalid Date/)).toBeNull()
  })

  it('shows totals, the replenishment list first, and what to do for each item', async () => {
    const base = { name: 'x', size: null, unit: 'pcs', price_inr: 10, reorder_level: 5, supplier: 'Ravi', low: false }
    mocks.getInventory.mockReset().mockResolvedValue([
      { ...base, id: 1, label: 'Wall plug 6 mm', showcase: 1, godown: 20, total: 21 },
      { ...base, id: 2, label: 'Hinge 3 inch', showcase: 12, godown: 30, total: 42 },
    ])
    mocks.getInventoryAttention.mockReset().mockResolvedValue([
      { ...base, id: 1, label: 'Wall plug 6 mm', showcase: 1, godown: 20, total: 21, showcase_restock: true, supplier_reorder: false,
        showcase_restock_qty: 4, supplier_reorder_qty: 0, recommended_action: 'bring_from_godown' },
    ])
    mocks.getMovements.mockReset().mockResolvedValue([])
    mocks.getSuppliers.mockReset().mockResolvedValue([])
    render(<Stock onPurchase={vi.fn()} />)

    expect(await screen.findByRole('tab', { name: 'Replenishment (1)' })).toBeTruthy()
    expect(screen.getAllByText('Bring from godown').length).toBeGreaterThan(0)
    expect(screen.getAllByText('4 to showcase').length).toBeGreaterThan(0)
    expect(screen.queryAllByText('Hinge 3 inch', { exact: false }).filter(node => node.closest('table, .stock-mobile')).length).toBe(0)

    fireEvent.click(screen.getByRole('tab', { name: 'All inventory (2)' }))
    expect(screen.getAllByText('Hinge 3 inch', { exact: false }).filter(node => node.closest('table, .stock-mobile')).length).toBeGreaterThan(0)
    fireEvent.change(screen.getByLabelText('Search stock'), { target: { value: 'hinge' } })
    expect(screen.queryAllByText('Wall plug 6 mm', { exact: false }).filter(node => node.closest('table, .stock-mobile')).length).toBe(0)
  })
})

describe('Stock filters', () => {
  it('filters by supplier and action, combines with search, and clears', async () => {
    const base = { name: 'x', size: null, unit: 'pcs', price_inr: 10, reorder_level: 5, low: false }
    const rows = [
      { ...base, id: 1, label: 'Wall plug 6 mm', supplier: 'Selvam', showcase: 1, godown: 20, total: 21 },
      { ...base, id: 2, label: 'Bib cock 1/2 inch', supplier: 'Ravi', showcase: 1, godown: 9, total: 10 },
      { ...base, id: 3, label: 'Air horn 12 V', supplier: 'Kumar', showcase: 0, godown: 0, total: 0 },
    ]
    const att = (row: typeof rows[number], action: string) => ({ ...row, showcase_restock: action !== 'reorder_from_supplier', supplier_reorder: action !== 'bring_from_godown',
      showcase_restock_qty: 1, supplier_reorder_qty: 1, recommended_action: action })
    mocks.getInventory.mockReset().mockResolvedValue(rows)
    mocks.getInventoryAttention.mockReset().mockResolvedValue([att(rows[0], 'bring_from_godown'), att(rows[1], 'bring_from_godown'), att(rows[2], 'reorder_from_supplier')])
    mocks.getMovements.mockReset().mockResolvedValue([])
    mocks.getSuppliers.mockReset().mockResolvedValue([])
    render(<Stock onPurchase={vi.fn()} />)
    const shown = (label: string) => screen.queryAllByText(label, { exact: false }).some(node => node.closest('table'))

    await screen.findByRole('tab', { name: 'Replenishment (3)' })
    fireEvent.change(screen.getByLabelText('Filter by action'), { target: { value: 'reorder_from_supplier' } })
    expect(shown('Air horn 12 V') && !shown('Wall plug 6 mm')).toBe(true)
    expect(screen.getByText('Showing 1 of 3')).toBeTruthy()

    fireEvent.change(screen.getByLabelText('Filter by action'), { target: { value: '' } })
    fireEvent.change(screen.getByLabelText('Filter by supplier'), { target: { value: 'Ravi' } })
    expect(shown('Bib cock 1/2 inch') && !shown('Air horn 12 V')).toBe(true)

    fireEvent.change(screen.getByLabelText('Search stock'), { target: { value: 'plug' } })
    expect(await screen.findByText('No products match these filters.')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(shown('Wall plug 6 mm') && shown('Bib cock 1/2 inch') && shown('Air horn 12 V')).toBe(true)
  })
})

describe('Stock for a brand-new shop', () => {
  it('asks the owner to import a CSV instead of showing demo data', async () => {
    mocks.getItems.mockReset().mockResolvedValue([])
    mocks.getInventory.mockReset().mockResolvedValue([])
    mocks.getInventoryAttention.mockReset().mockResolvedValue([])
    mocks.getMovements.mockReset().mockResolvedValue([])
    mocks.getSuppliers.mockReset().mockResolvedValue([])
    render(<Stock onPurchase={vi.fn()} />)
    expect(await screen.findByText('Your shop is empty.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Download CSV template' })).toBeTruthy()
    expect(screen.getByLabelText('Import products file')).toBeTruthy()
  })

  it('opens the details of the product on that row', async () => {
    const base = { name: 'x', size: null, unit: 'pcs', price_inr: 10, reorder_level: 5, supplier: 'Ravi', low: false, showcase: 1, godown: 2, total: 3 }
    mocks.getInventory.mockReset().mockResolvedValue([{ ...base, id: 7, label: 'Hinge 3 inch' }])
    mocks.getInventoryAttention.mockReset().mockResolvedValue([])
    mocks.getMovements.mockReset().mockResolvedValue([])
    mocks.getSuppliers.mockReset().mockResolvedValue([])
    const onDetails = vi.fn()
    render(<Stock onPurchase={vi.fn()} onDetails={onDetails} />)
    fireEvent.click(await screen.findByRole('tab', { name: 'All inventory (1)' }))
    fireEvent.click(screen.getByRole('button', { name: 'Details' }))
    expect(onDetails).toHaveBeenCalledWith(7)
  })
})
