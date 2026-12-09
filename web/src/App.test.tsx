import { fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'

const mocks = vi.hoisted(() => ({ getHealth: vi.fn(), getSettings: vi.fn(), getBriefing: vi.fn(), getRequests: vi.fn(), getItems: vi.fn(), getInventory: vi.fn(), getInventoryAttention: vi.fn(), getMovements: vi.fn(), getCustomers: vi.fn(), getSuppliers: vi.fn(), getInsights: vi.fn(), getBills: vi.fn(), getPurchases: vi.fn(), getPayments: vi.fn() }))
vi.mock('./api', () => ({
  ...{
    getHealth: mocks.getHealth, getSettings: mocks.getSettings, getBriefing: mocks.getBriefing, getRequests: mocks.getRequests,
    getItems: mocks.getItems, getInventory: mocks.getInventory, getInventoryAttention: mocks.getInventoryAttention,
    getMovements: mocks.getMovements, getCustomers: mocks.getCustomers, getSuppliers: mocks.getSuppliers,
    getInsights: mocks.getInsights, getBills: mocks.getBills, getPurchases: mocks.getPurchases, getPayments: mocks.getPayments,
    getSalesInsights: vi.fn().mockResolvedValue({ period_days: 7, total_sales_inr: 0, completed_bill_count: 0, average_bill_inr: 0, sales_by_day: [], best_selling: [], sales_by_category: [] }),
    getMonthlyReport: vi.fn().mockResolvedValue({ period_start:'2026-12-01',period_end_exclusive:'2027-01-01',posted_sales_inr:0,posted_bill_count:0,customer_request_count:0,fulfilled_request_count:0,estimated_request_value_inr:0,request_value_unknown_count:0,receipt_count:0,products_received:0,units_received:0,shortage_count:0,sales_recovered_from_requests_inr:null,reorders_in_time_count:null,request_value_basis:'Current catalogue price; an estimate, not recorded sales revenue.' }),
  },
  getOrderDraft: vi.fn(), updateSettings: vi.fn(), markCalled: vi.fn(), undoRequest: vi.fn(), receiveStock: vi.fn(),
  interpret: vi.fn(), confirm: vi.fn(), cancel: vi.fn(), loadSampleData: vi.fn(), transcribeAudio: vi.fn(),
  speechRecognitionSupported: () => false,
}))

describe('main navigation', () => {
  beforeEach(() => {
    window.history.replaceState({}, '', '/')
    window.localStorage.clear()
    mocks.getHealth.mockReset().mockResolvedValue({ ok: true, keys: { openai: false, groq: false, local_ai: false, google_tts: false } })
    mocks.getSettings.mockReset().mockResolvedValue({ shop_name: '', phone: '', address: '', language: 'Tamil', units: { quantity: 'pcs' } })
    mocks.getBriefing.mockReset().mockResolvedValue({ reply_ta: '', reply_en: '', low_stock: [], turned_away: [], turned_away_value_inr: 0, turned_away_unknown_count: 0, callbacks: [], reorder: [], sales_today_inr: 0, sales_yesterday_inr: 0, sales_last_7_days: [], recent_activity: [] })
    mocks.getRequests.mockReset().mockResolvedValue([]); mocks.getItems.mockReset().mockResolvedValue([])
    mocks.getInventory.mockReset().mockResolvedValue([]); mocks.getInventoryAttention.mockReset().mockResolvedValue([])
    mocks.getMovements.mockReset().mockResolvedValue([]); mocks.getCustomers.mockReset().mockResolvedValue([])
    mocks.getSuppliers.mockReset().mockResolvedValue([]); mocks.getInsights.mockReset().mockResolvedValue({ days: 7, turned_away_count: 0, turned_away_value_inr: 0, turned_away_unknown_count: 0, called_back_count: 0, called_back_value_inr: 0, most_asked: [], shortages: 0, deliveries: 0 })
    mocks.getBills.mockReset().mockResolvedValue([]); mocks.getPurchases.mockReset().mockResolvedValue([]); mocks.getPayments.mockReset().mockResolvedValue([])
  })

  it('opens Home first and exposes each requested destination', async () => {
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Home' })).toBeTruthy()
    for (const destination of ['Talk', 'Billing', 'Stock', 'Requests']) expect(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: destination })).toBeTruthy()
    const workspace = screen.getByRole('navigation', { name: 'Workspace navigation' })
    for (const destination of ['Customers', 'Suppliers', 'Intelligence', 'Transactions', 'Catalogue', 'Product information', 'Purchases', 'Payments & credit', 'Import & export', 'Reminders', 'Audit logs', 'Settings']) expect(within(workspace).getByRole('button', { name: destination })).toBeTruthy()
    expect(within(workspace).queryByRole('button', { name: 'Modules' })).toBeNull()
  })

  it('shows the grouped workspace navigation on desktop', async () => {
    render(<App />)
    const nav = screen.getByRole('navigation', { name: 'Workspace navigation' })
    expect(within(nav).getByRole('heading', { name: 'Operations' })).toBeTruthy()
    expect(within(nav).getByRole('button', { name: 'Billing' })).toBeTruthy()
    expect(within(nav).getByRole('button', { name: 'Talk' })).toBeTruthy()
  })

  it('opens the read-only Transactions screen from navigation', async () => {
    render(<App />)
    fireEvent.click(within(screen.getByRole('navigation', { name: 'Workspace navigation' })).getByRole('button', { name: 'Transactions' }))
    expect(await screen.findByRole('heading', { name: 'Transactions' })).toBeTruthy()
    expect(window.location.hash).toBe('#transactions')
  })

  it('starts with Talk open, because voice is the main way to use Munshi', async () => {
    render(<App />)
    await screen.findByRole('heading', { name: 'Home' })
    expect(screen.getByRole('dialog', { name: 'Talk to Munshi' })).toBeTruthy()
  })

  it('keeps one responsive layout and does not expose unrequested appearance toggles', async () => {
    render(<App />)
    await screen.findByRole('heading', { name: 'Home' })
    expect(screen.queryByRole('button', { name: 'Browser' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Mobile' })).toBeNull()
    expect(screen.queryByRole('button', { name: /dark mode|light mode/i })).toBeNull()
    expect(screen.getByRole('heading', { name: 'Home' })).toBeTruthy()
    fireEvent.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Stock' }))
    expect(await screen.findByRole('heading', { name: 'Stock' })).toBeTruthy()
    expect(screen.getByRole('dialog', { name: 'Talk to Munshi' })).toBeTruthy()
  })

  it('opens Talk as an overlay without navigating away from Home', async () => {
    render(<App />)
    await screen.findByRole('heading', { name: 'Home' })
    fireEvent.click(screen.getByRole('button', { name: 'Close Talk' }))
    fireEvent.click(screen.getByRole('button', { name: 'Open Talk with Munshi' }))
    expect(screen.getByRole('dialog', { name: 'Talk to Munshi' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Home' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Close Talk' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(screen.getByRole('heading', { name: 'Home' })).toBeTruthy()
  })

  it('opens Talk and starts the microphone with Shift+Space', async () => {
    render(<App />)
    await screen.findByRole('heading', { name: 'Home' })
    fireEvent.click(screen.getByRole('button', { name: 'Close Talk' }))
    fireEvent.keyDown(window, { key: ' ', code: 'Space', shiftKey: true })
    expect(screen.getByRole('dialog', { name: 'Talk to Munshi' })).toBeTruthy()
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByRole('alert').textContent).toContain('Speech recognition is not supported')
  })

  it('does not capture Shift+Space while typing', async () => {
    render(<App />)
    await screen.findByRole('heading', { name: 'Home' })
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    const input = screen.getByLabelText('Type what happened')
    fireEvent.keyDown(input, { key: ' ', code: 'Space', shiftKey: true })
    expect(screen.queryByRole('alert')).toBeNull()
    expect(input).toBeTruthy()
  })

  it('opens Talk from the navigation as a split panel without replacing the current page', async () => {
    render(<App />)
    await screen.findByRole('heading', { name: 'Home' })
    fireEvent.click(screen.getByRole('button', { name: 'Close Talk' }))
    fireEvent.click(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Talk' }))
    expect(screen.getByRole('dialog', { name: 'Talk to Munshi' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Home' })).toBeTruthy()
    expect(within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('button', { name: 'Talk' }).getAttribute('aria-current')).toBe('page')
  })

  it('keeps Talk available alongside the Intelligence screen', async () => {
    render(<App />)
    fireEvent.click(within(screen.getByRole('navigation', { name: 'Workspace navigation' })).getByRole('button', { name: 'Intelligence' }))
    expect(await screen.findByRole('heading', { name: 'Intelligence & Analytics' })).toBeTruthy()
    expect(screen.getByRole('dialog', { name: 'Talk to Munshi' })).toBeTruthy()
    expect(document.querySelector('.app-shell')?.classList.contains('talk-open')).toBe(true)
  })

  it('shows Settings from the main navigation', async () => {
    render(<App />)
    fireEvent.click(screen.getAllByRole('button', { name: 'Settings' })[0])
    expect(await screen.findByText('PREFERENCES & STATUS')).toBeTruthy()
  })

  it('restores a screen from a browser hash route', async () => {
    window.history.pushState(null, '', '#stock')
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Stock' })).toBeTruthy()
  })

  it('opens operational areas as independent screens', async () => {
    render(<App />)
    const nav = screen.getByRole('navigation', { name: 'Workspace navigation' })
    fireEvent.click(within(nav).getByRole('button', { name: 'Purchases' }))
    expect(await screen.findByRole('heading', { name: 'Purchases' })).toBeTruthy()
    expect(window.location.hash).toBe('#purchases')
    expect(screen.queryByRole('navigation', { name: 'Shop operations' })).toBeNull()
  })

  it('shows all screens in the mobile More menu', async () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'More' }))
    const nav = screen.getByRole('navigation', { name: 'All screens' })
    fireEvent.click(within(nav).getByRole('button', { name: 'Reminders' }))
    expect(await screen.findByRole('heading', { name: 'Reminders and follow-ups' })).toBeTruthy()
    expect(screen.queryByRole('navigation', { name: 'All screens' })).toBeNull()
  })
})
