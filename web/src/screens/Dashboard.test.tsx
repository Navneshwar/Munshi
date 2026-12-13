import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Dashboard from './Dashboard'

const mocks = vi.hoisted(() => ({ getBriefing: vi.fn(), getInventoryAttention: vi.fn(), getReminders: vi.fn(), getPurchases: vi.fn(), getSettings: vi.fn(), getSalesInsights: vi.fn(), onNavigate: vi.fn() }))
vi.mock('../api', async importOriginal => ({ ...await importOriginal<typeof import('../api')>(), getBalances: vi.fn().mockResolvedValue({ total_receivable_inr: 1200, total_payable_inr: 800, customers: [{ id: 1, name: 'Murugan', outstanding: 1200, open_bills: 2 }], suppliers: [{ id: 3, name: 'Kumar', outstanding: 800, open_bills: 1 }] }), getBriefing: mocks.getBriefing, getInventoryAttention: mocks.getInventoryAttention, getReminders: mocks.getReminders, getPurchases: mocks.getPurchases, getSettings: mocks.getSettings, getSalesInsights: mocks.getSalesInsights }))

describe('Home dashboard', () => {
  beforeEach(() => {
    mocks.getBriefing.mockReset().mockResolvedValue({
      reply_ta: '', reply_en: '', low_stock: [{ id: 1, name: 'CPVC pipe', size: null, label: 'CPVC pipe', unit: 'pcs', price_inr: 160, reorder_level: 3, supplier: null, showcase: 1, godown: 0, total: 1, low: true }], turned_away: [{ id: 2, customer: 'Murugan', customer_phone: null, item_id: 12, item: 'CPVC pipe', size: null, count: 1, value_inr: 160, status: 'waiting', created_at: '2026-11-30T10:00:00', arrived_at: null, called_at: null }], turned_away_value_inr: 0,
      turned_away_unknown_count: 0, callbacks: [{ id: 3, customer: 'Ravi', customer_phone: '9876543210', item_id: 13, item: 'Teflon tape', size: null, count: 2, value_inr: 20, status: 'arrived', created_at: '2026-11-30T10:00:00', arrived_at: '2026-11-30T10:01:00', called_at: null, reply_ta: '', reply_en: '' }], reorder: [], sales_today_inr: 8450,
      sales_yesterday_inr: 7000, sales_change_percent: 21,
      sales_last_7_days: [{ date: '2026-11-30', sales_inr: 8450 }],
      recent_activity: [
        { type: 'bill', description: 'Billed 2 × CPVC pipe', created_at: '2026-11-30T10:00:00', total_inr: 320 },
        { type: 'bill', description: 'Billed 1 × Teflon tape', created_at: '2026-11-30T10:01:00', total_inr: 10 },
        { type: 'receive', description: 'Received 4 × Anchor bolt', created_at: '2026-11-30T10:02:00' },
        { type: 'move', description: 'Moved 2 × Engine oil', created_at: '2026-11-30T10:03:00' },
      ],
    })
    mocks.getInventoryAttention.mockReset().mockResolvedValue([{ id: 1, name: 'CPVC pipe', size: null, label: 'CPVC pipe', unit: 'pcs', price_inr: 160, reorder_level: 3, supplier: null, showcase: 1, godown: 0, total: 1, low: true, showcase_restock: false, supplier_reorder: true, showcase_restock_qty: 0, supplier_reorder_qty: 5, recommended_action: 'reorder_from_supplier' }])
    mocks.onNavigate.mockReset()
    mocks.getReminders.mockReset().mockResolvedValue([])
    mocks.getPurchases.mockReset().mockResolvedValue([])
    mocks.getSettings.mockReset().mockResolvedValue({ shop_name: 'Murugan Hardware', phone: null, address: null, language: 'ta', units: {} })
    mocks.getSalesInsights.mockReset().mockResolvedValue({ sales_by_day: [] })
  })

  it('renders real briefing values and directs quick actions to app flows', async () => {
    render(<Dashboard onNavigate={mocks.onNavigate} />)
    expect((await screen.findAllByText('₹8,450')).length).toBeGreaterThan(0)
    const metrics = within(screen.getByLabelText('Shop overview metrics'))
    expect(metrics.getByText('Waiting customers')).toBeTruthy()
    expect(metrics.getByText('Callbacks ready')).toBeTruthy()
    expect(metrics.getByText('Low stock products')).toBeTruthy()
    expect(screen.getByText('1 pcs in stock · reorder level 3 pcs')).toBeTruthy()
    expect(screen.getByText('Billed 2 × CPVC pipe')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'New sale' }))
    expect(mocks.onNavigate).toHaveBeenCalledWith('Billing')
  })

  it('reports dashboard loading failures', async () => {
    mocks.getBriefing.mockRejectedValueOnce(new Error('Service unavailable'))
    render(<Dashboard onNavigate={mocks.onNavigate} />)
    expect((await screen.findByRole('alert')).textContent).toContain('Service unavailable')
    await waitFor(() => expect(mocks.getBriefing).toHaveBeenCalledOnce())
  })

  it('opens full records from each highlighted metric and provides follow-up actions', async () => {
    render(<Dashboard onNavigate={mocks.onNavigate} />)
    fireEvent.click(await screen.findByRole('button', { name: 'View waiting customers details' }))
    expect(within(screen.getByRole('dialog')).getByText('Murugan')).toBeTruthy()
    expect(within(screen.getByRole('dialog')).getByText(/Quantity: 1/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Close dialog' }))
    fireEvent.click(screen.getByRole('button', { name: 'View callbacks ready details' }))
    expect(within(screen.getByRole('dialog')).getByRole('link', { name: 'Call 9876543210' }).getAttribute('href')).toBe('tel:9876543210')
    fireEvent.click(screen.getByRole('button', { name: 'Close dialog' }))
    fireEvent.click(screen.getByRole('button', { name: 'View low stock products details' }))
    expect(within(screen.getByRole('dialog')).getByText(/Showcase: 1/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Manage inventory' }))
    expect(mocks.onNavigate).toHaveBeenCalledWith('Stock')
    expect(await screen.findByLabelText('Payment collection reminder')).toBeTruthy()
  })

  it('renders PostgreSQL timestamps with an offset in recent activity', async () => {
    mocks.getBriefing.mockResolvedValueOnce({
      reply_ta: '', reply_en: '', low_stock: [], turned_away: [], turned_away_value_inr: 0, turned_away_unknown_count: 0,
      callbacks: [], reorder: [], recent_activity: [{ type: 'move', description: 'Moved anchor bolt', created_at: '2026-11-30T10:00:00+00:00' }],
    })
    render(<Dashboard onNavigate={mocks.onNavigate} />)
    expect(await screen.findByText('Moved anchor bolt')).toBeTruthy()
    expect(screen.queryByText('Invalid Date')).toBeNull()
  })

  it('uses equal follow-up tabs and reveals longer lists on demand', async () => {
    render(<Dashboard onNavigate={mocks.onNavigate} />)
    expect(await screen.findByRole('tab', { name: /Low stock/ })).toBeTruthy()
    expect(screen.getAllByRole('tab')).toHaveLength(3)
    expect(screen.getByText('1 pcs in stock · reorder level 3 pcs')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'View more (1)' }))
    expect(await screen.findByText('Billed 1 × Teflon tape')).toBeTruthy()

    fireEvent.click(screen.getByRole('tab', { name: /Waiting customers/ }))
    expect(await screen.findByRole('heading', { name: 'Customer requests' })).toBeTruthy()
    expect(screen.getByText('Murugan · CPVC pipe')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: /Callbacks/ }))
    expect(await screen.findByText('Ravi · Teflon tape')).toBeTruthy()
  })
})
