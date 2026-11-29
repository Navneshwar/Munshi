import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Dashboard from './Dashboard'

const mocks = vi.hoisted(() => ({ getBriefing: vi.fn(), getInventoryAttention: vi.fn(), onNavigate: vi.fn(), onTalk: vi.fn() }))
vi.mock('../api', async importOriginal => ({ ...await importOriginal<typeof import('../api')>(), getBriefing: mocks.getBriefing, getInventoryAttention: mocks.getInventoryAttention }))

describe('Home dashboard', () => {
  beforeEach(() => {
    mocks.getBriefing.mockReset().mockResolvedValue({
      reply_ta: '', reply_en: '', low_stock: [], turned_away: [], turned_away_value_inr: 0,
      turned_away_unknown_count: 0, callbacks: [], reorder: [], sales_today_inr: 8450,
      sales_yesterday_inr: 7000, sales_change_percent: 21,
      sales_last_7_days: [{ date: '2026-11-30', sales_inr: 8450 }],
      recent_activity: [{ type: 'bill', description: 'Billed 2 × CPVC pipe', created_at: '2026-11-30T10:00:00', total_inr: 320 }],
    })
    mocks.getInventoryAttention.mockReset().mockResolvedValue([{ id: 1, name: 'CPVC pipe', size: null, label: 'CPVC pipe', unit: 'pcs', price_inr: 160, reorder_level: 3, supplier: null, showcase: 1, godown: 0, total: 1, low: true, showcase_restock: false, supplier_reorder: true, showcase_restock_qty: 0, supplier_reorder_qty: 5, recommended_action: 'reorder_from_supplier' }])
    mocks.onNavigate.mockReset(); mocks.onTalk.mockReset()
  })

  it('renders real briefing values and directs quick actions to app flows', async () => {
    render(<Dashboard onNavigate={mocks.onNavigate} onTalk={mocks.onTalk} />)
    expect(await screen.findByText('₹8,450')).toBeTruthy()
    expect(screen.getByText('Reorder 5 from supplier')).toBeTruthy()
    expect(screen.getByText('Billed 2 × CPVC pipe')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'New bill' }))
    fireEvent.click(screen.getByRole('button', { name: 'Talk to Munshi' }))
    expect(mocks.onNavigate).toHaveBeenCalledWith('Billing')
    expect(mocks.onTalk).toHaveBeenCalledOnce()
  })

  it('reports dashboard loading failures', async () => {
    mocks.getBriefing.mockRejectedValueOnce(new Error('Service unavailable'))
    render(<Dashboard onNavigate={mocks.onNavigate} onTalk={mocks.onTalk} />)
    expect((await screen.findByRole('alert')).textContent).toContain('Service unavailable')
    await waitFor(() => expect(mocks.getBriefing).toHaveBeenCalledOnce())
  })
})
