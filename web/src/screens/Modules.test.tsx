import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Modules from './Modules'
vi.mock('../components/DialogProvider', () => ({ useDialogs: () => ({ confirm: vi.fn().mockResolvedValue(true), prompt: vi.fn().mockResolvedValue(null), notify: vi.fn() }) }))

const mocks = vi.hoisted(() => ({
  getCatalogue: vi.fn(), getCategories: vi.fn(), getSuppliers: vi.fn(), getItems: vi.fn(), getPurchases: vi.fn(), getPurchase: vi.fn(),
  createPurchase: vi.fn(), postPurchase: vi.fn(), receiveStock: vi.fn(), previewImport: vi.fn(), commitImport: vi.fn(), downloadExport: vi.fn(),
  createCategory: vi.fn(), createCatalogueProduct: vi.fn(), changeSellingPrice: vi.fn(), getPriceHistory: vi.fn(), updateCatalogueProduct: vi.fn(),
  getCustomers: vi.fn(), getPayments: vi.fn(), getCustomerCredit: vi.fn(), getSupplierOutstanding: vi.fn(),
  recordPayment: vi.fn(), allocatePayment: vi.fn(), setCustomerCreditPolicy: vi.fn(),
  getReminders: vi.fn(), createReminder: vi.fn(), updateReminder: vi.fn(), snoozeReminder: vi.fn(),
  completeReminder: vi.fn(), cancelReminder: vi.fn(), getReminderHistory: vi.fn(),
  getAuditEvents: vi.fn(), getProductInformation: vi.fn(),
}))
vi.mock('../api', async importOriginal => ({
  ...await importOriginal<typeof import('../api')>(), getBalances: vi.fn().mockResolvedValue({ total_receivable_inr: 1200, total_payable_inr: 800, customers: [{ id: 1, name: 'Murugan', outstanding: 1200, open_bills: 2 }], suppliers: [{ id: 3, name: 'Kumar', outstanding: 800, open_bills: 1 }] }),
  ...mocks,
}))

describe('Catalogue, purchasing, and data tools', () => {
  beforeEach(() => {
    for (const mock of Object.values(mocks)) mock.mockReset()
    mocks.getCatalogue.mockResolvedValue([]); mocks.getCategories.mockResolvedValue([])
    mocks.getSuppliers.mockResolvedValue([{ id: 'supplier-1', name: 'Ravi Traders', whatsapp: '919800000002', items: [] }])
    mocks.getCustomers.mockResolvedValue([{ id: 'customer-1', name: 'Murugan', phone: null, requests: [] }])
    mocks.getPayments.mockResolvedValue([])
    mocks.getCustomerCredit.mockResolvedValue({ customer_id: 'customer-1', customer_name: 'Murugan', invoiced: 0, paid: 0, outstanding: 0, policy: null, bills: [] })
    mocks.getSupplierOutstanding.mockResolvedValue({ supplier_id: 'supplier-1', supplier_name: 'Ravi Traders', invoiced: 0, paid: 0, outstanding: 0, bills: [] })
    mocks.getItems.mockResolvedValue([{ id: 'product-1', name: 'PVC pipe', size: null, label: 'PVC pipe', unit: 'pcs', price_inr: 30, reorder_level: 3, supplier: null, showcase: 0, godown: 0, total: 0, low: false }])
    mocks.getPurchases.mockResolvedValue([])
    mocks.getReminders.mockResolvedValue([])
    mocks.getAuditEvents.mockResolvedValue({ items: [], total: 0, limit: 50, offset: 0 })
    mocks.getProductInformation.mockResolvedValue({
      id: 'product-1', name: 'PVC pipe', brand: null, manufacturer_name: null, variant: null, product_code: null,
      category_id: null, category_name: 'Pipes', size_value: null, size_unit: null, base_unit: 'pcs', reorder_level: 2,
      description: null, current_selling_price: 30, status: 'active', aliases: [], locations: [{ id: 'showcase', name: 'Showcase', quantity: 8 }],
      batches: [], lot_guidance: { stock_rotation: false, expiry: false, available_lot_count: 0, recommendation_reason: null, recommended_lot: null }, suppliers: [], purchase_history: [], price_history: [], movements: [],
      sales_by_day: [{ date: '2026-12-08', units: 0, revenue_inr: 0 }, { date: '2026-12-09', units: 2, revenue_inr: 60 }], granularity: 'day', start: '2026-12-01', end: '2026-12-31', avg_purchase_cost: 10, tax_rate: 18,
      sales_history: [{ bill_id: 'b1', bill_number: 'S-00001', bill_date: '2026-12-09T10:00:00+05:30', bill_type: 'cash', customer: null, quantity: 2, unit: 'pcs', unit_price: 30, tax: 10.8, line_total: 70.8 }],
      sales: { units_sold: 2, revenue: 60, known_cost_units: 2, unknown_cost_units: 0, known_cogs: 20, known_cost_revenue: 60, unknown_cost_revenue: 0, period_days: 30, velocity_per_day: 0.0667, days_of_stock: 120, classification: 'selling', gross_profit_on_known_cost: 40 },
      stock_investment: { known_cost_inr: 80, unknown_cost_quantity: 0 },
    })
  })

  it('previews an import and commits only a ready job', async () => {
    mocks.previewImport.mockResolvedValue({ id: 'job-1', module: 'products', contract_version: 'v2', status: 'ready', counts: { total: 1, valid: 1, invalid: 0 }, rows: [{ row_number: 2, data: { name: 'PVC pipe' }, status: 'valid', errors: [] }] })
    mocks.commitImport.mockResolvedValue({ id: 'job-1', status: 'committed', counts: { committed: 1 } })
    render(<Modules />)
    fireEvent.click(screen.getByRole('button', { name: 'Import & export' }))
    const file = new File(['name,base_unit\nPVC pipe,pcs'], 'products.csv', { type: 'text/csv' })
    fireEvent.change(screen.getByLabelText('Import file'), { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: 'Preview import' }))
    expect(await screen.findByText('Row 2: PVC pipe · valid')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Commit valid import' }))
    await waitFor(() => expect(mocks.commitImport).toHaveBeenCalledWith('job-1'))
    expect(await screen.findByText('1 records imported successfully.')).toBeTruthy()
  })

  it('confirms an order only after WhatsApp, then records each physical receipt as a lot', async () => {
    const savedBill = { id: 'bill-1', supplier_id: 'supplier-1', bill_number: 'R-10', bill_date: '2026-12-09', due_date: null, status: 'draft' as const, subtotal: 60, discount_total: 0, tax_total: 0, grand_total: 60, lines: [{ id: 'line-1', product_id: 'product-1', description_snapshot: 'PVC pipe', quantity: 2, unit: 'pcs', unit_cost: 30, discount: 0, tax: 0, line_total: 60, received_quantity: 0 }] }
    const postedBill = { ...savedBill, status: 'posted' as const }
    mocks.createPurchase.mockResolvedValue(savedBill); mocks.postPurchase.mockResolvedValue(postedBill)
    mocks.receiveStock.mockResolvedValue({ balances: { showcase: 0, godown: 2, total: 2 }, callbacks: [] })
    mocks.getPurchase.mockResolvedValue({ ...postedBill, lines: [{ ...savedBill.lines[0], received_quantity: 2 }] })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    render(<Modules />)
    fireEvent.click(screen.getByRole('button', { name: 'Purchases' }))
    const newPurchaseButton = screen.getByRole('button', { name: 'New Purchase' })
    await waitFor(() => expect((newPurchaseButton as HTMLButtonElement).disabled).toBe(false))
    fireEvent.click(newPurchaseButton)
    fireEvent.change(await screen.findByLabelText('Supplier'), { target: { value: 'supplier-1' } })
    fireEvent.change(screen.getByLabelText('Supplier bill number'), { target: { value: 'R-10' } })
    fireEvent.change(screen.getByLabelText('Product'), { target: { value: 'product-1' } })
    fireEvent.change(screen.getByLabelText('Quantity'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('Unit cost (₹)'), { target: { value: '30' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save purchase draft' }))
    expect(await screen.findByText('Purchase bill R-10')).toBeTruthy()
    expect(screen.getByText(/Please confirm this order from our shop/)).toBeTruthy()
    expect((screen.getByRole('button', { name: 'I sent it' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(screen.getByRole('link', { name: 'Send on WhatsApp' }))
    fireEvent.click(screen.getByRole('button', { name: 'I sent it' }))
    await waitFor(() => expect(mocks.postPurchase).toHaveBeenCalledWith('bill-1', undefined))
    expect(await screen.findByText(/Record a physical delivery into Godown/)).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Expiry date (optional)'), { target: { value: '2027-04-01' } })
    fireEvent.click(screen.getByRole('button', { name: 'Record receipt' }))
    await waitFor(() => expect(mocks.receiveStock).toHaveBeenCalledWith('product-1', 2, 'godown', expect.any(String), {
      unit_cost: 30, expiry_date: '2027-04-01', lot_number: null, purchase_bill_line_id: 'line-1', supplier_id: 'supplier-1',
    }))
    expect(screen.getAllByText('received')).toHaveLength(2)
  })

  it('shows customer credit and records an owner-confirmed payment', async () => {
    mocks.recordPayment.mockResolvedValue({ id: 'payment-1' })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    render(<Modules />)
    fireEvent.click(screen.getByRole('button', { name: 'Credit & payments' }))
    await screen.findByRole('heading', { name: 'Credit & payments' })
    fireEvent.change(await screen.findByLabelText('Customer'), { target: { value: 'customer-1' } })
    expect((await screen.findAllByText('₹0.00')).length).toBe(3)
    fireEvent.change(screen.getByLabelText('Amount (₹)'), { target: { value: '120' } })
    fireEvent.change(screen.getByLabelText('Method'), { target: { value: 'UPI' } })
    fireEvent.click(screen.getByRole('button', { name: 'Record payment' }))
    await waitFor(() => expect(mocks.recordPayment).toHaveBeenCalledWith(expect.objectContaining({
      counterparty_type: 'customer', customer_id: 'customer-1', direction: 'in', amount: 120, method: 'UPI',
    }), expect.any(String)))
  })

  it('creates and completes a reminder', async () => {
    mocks.createReminder.mockResolvedValue({ id: 'reminder-1', status: 'pending' })
    mocks.getReminders.mockResolvedValue([{ id: 'reminder-1', reason: 'Call Ravi about delivery', due_at: '2026-12-10T10:00:00Z', status: 'pending', is_due: false, linked_entity_type: null, linked_entity_id: null, snoozed_until: null, completed_at: null, created_at: '2026-12-09T10:00:00Z' }])
    mocks.completeReminder.mockResolvedValue({ id: 'reminder-1', status: 'completed' })
    render(<Modules />)
    fireEvent.click(screen.getByRole('button', { name: 'Reminders' }))
    fireEvent.change(await screen.findByLabelText('Reminder'), { target: { value: 'Call Ravi about delivery' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add reminder' }))
    await waitFor(() => expect(mocks.createReminder).toHaveBeenCalledWith(expect.objectContaining({ reason: 'Call Ravi about delivery', due_at: expect.any(String) })))
    expect(await screen.findByText('Call Ravi about delivery')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Complete' }))
    await waitFor(() => expect(mocks.completeReminder).toHaveBeenCalledWith('reminder-1'))
  })

  it('searches the shop audit log', async () => {
    mocks.getAuditEvents.mockResolvedValue({ items: [{ id: 'event-1', event_type: 'inventory.received', entity_type: 'product', entity_id: 'product-1', description: 'Received PVC pipe stock', before_state: null, after_state: null, metadata: {}, correlation_id: null, created_at: '2026-12-09T10:00:00Z' }], total: 1, limit: 50, offset: 0 })
    render(<Modules />)
    fireEvent.click(screen.getByRole('button', { name: 'Logs' }))
    fireEvent.change(await screen.findByLabelText('Search activity'), { target: { value: 'PVC pipe' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(await screen.findByText('Received PVC pipe stock')).toBeTruthy()
    await waitFor(() => expect(mocks.getAuditEvents).toHaveBeenCalledWith('PVC pipe', '', 50, 0))
  })

  it('shows catalogue and stock intelligence for a selected product', async () => {
    mocks.getCatalogue.mockResolvedValue([{ id: 'product-1', name: 'PVC pipe', brand: null, manufacturer_name: null, variant: null, product_code: null, category_id: null, size_value: null, size_unit: null, base_unit: 'pcs', reorder_level: 2, description: null, current_selling_price: 30, status: 'active' }])
    render(<Modules />)
    fireEvent.click(screen.getByRole('button', { name: 'Product information' }))
    expect(await screen.findByText('Sales of this product')).toBeTruthy()
    expect(screen.getByText('Avg. purchase cost')).toBeTruthy()
    expect(screen.getByText('+ GST 18%')).toBeTruthy()
    expect(screen.getByRole('figure', { name: 'Units of PVC pipe sold' })).toBeTruthy()
    expect(screen.getByText('Quantity (pcs)', { selector: '.line-chart-ytitle' })).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Sales History' }))
    expect(await screen.findByText('S-00001')).toBeTruthy()
    expect(mocks.getProductInformation).toHaveBeenCalledWith('product-1', expect.objectContaining({ start: expect.any(String), end: expect.any(String) }))
  })
})

describe('Catalogue price history', () => {
  it('closes the history row when History is clicked again', async () => {
    mocks.getCatalogue.mockResolvedValue([{ id: 'product-1', name: 'PVC pipe', brand: null, manufacturer_name: null, variant: null, product_code: null, category_id: null, size_value: null, size_unit: null, base_unit: 'pcs', reorder_level: 2, description: null, current_selling_price: 30, status: 'active' }])
    mocks.getPriceHistory.mockResolvedValue([])
    render(<Modules />)
    fireEvent.click(await screen.findByRole('button', { name: 'History' }))
    expect(await screen.findByText('Selling price history')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'History' }))
    expect(screen.queryByText('Selling price history')).toBeNull()
  })
})
