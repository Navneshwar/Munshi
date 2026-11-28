import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'

const mocks = vi.hoisted(() => ({ getHealth: vi.fn(), getBriefing: vi.fn(), getRequests: vi.fn(), getItems: vi.fn(), getCustomers: vi.fn(), getSuppliers: vi.fn(), getInsights: vi.fn() }))

vi.mock('./api', () => ({
  getHealth: mocks.getHealth,
  getBriefing: mocks.getBriefing,
  getRequests: mocks.getRequests,
  getItems: mocks.getItems,
  getCustomers: mocks.getCustomers,
  getSuppliers: mocks.getSuppliers,
  getInsights: mocks.getInsights,
  getOrderDraft: vi.fn(),
  markCalled: vi.fn(),
  undoRequest: vi.fn(),
  receiveStock: vi.fn(),
  interpret: vi.fn(),
  confirm: vi.fn(),
  cancel: vi.fn(),
  loadSampleData: vi.fn(),
}))

describe('main navigation', () => {
  beforeEach(() => {
    mocks.getHealth.mockReset().mockResolvedValue({ ok: true, keys: { openai: false, google_tts: false } })
    mocks.getBriefing.mockReset().mockResolvedValue({ reply_ta: '', reply_en: '', low_stock: [], turned_away: [], turned_away_value_inr: 0, turned_away_unknown_count: 0, callbacks: [], reorder: [] })
    mocks.getRequests.mockReset().mockResolvedValue([])
    mocks.getItems.mockReset().mockResolvedValue([])
    mocks.getCustomers.mockReset().mockResolvedValue([])
    mocks.getSuppliers.mockReset().mockResolvedValue([])
    mocks.getInsights.mockReset().mockResolvedValue({ days: 7, turned_away_count: 0, turned_away_value_inr: 0, turned_away_unknown_count: 0, called_back_count: 0, called_back_value_inr: 0, most_asked: [], shortages: 0, deliveries: 0 })
  })

  it('closes Settings when a bottom tab is selected', async () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Open settings' }))
    expect(await screen.findByText('PREFERENCES & STATUS')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Stock' }))

    expect(await screen.findByText('SHOP INVENTORY')).toBeTruthy()
    expect(screen.queryByText('PREFERENCES & STATUS')).toBeNull()
  })

  it('opens the new Business section from More', async () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'More' }))

    expect(await screen.findByText('SHOP BUSINESS')).toBeTruthy()
    expect(await screen.findByText('No customer requests yet.')).toBeTruthy()
  })
})
