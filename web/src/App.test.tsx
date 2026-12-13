import { fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'

const mocks = vi.hoisted(() => ({
  getHealth: vi.fn(),
  getSettings: vi.fn(),
  getBriefing: vi.fn(),
  getRequests: vi.fn(),
  getItems: vi.fn(),
  getInventory: vi.fn(),
  getInventoryAttention: vi.fn(),
  getMovements: vi.fn(),
  getCustomers: vi.fn(),
  getSuppliers: vi.fn(),
  getInsights: vi.fn(),
  getBills: vi.fn(),
  getPurchases: vi.fn(),
  getPayments: vi.fn(),
  getReminders: vi.fn(),
}))

vi.mock('./components/DialogProvider', async importOriginal => ({ ...(await importOriginal<typeof import('./components/DialogProvider')>()), useDialogs: () => ({ confirm: vi.fn().mockResolvedValue(true), prompt: vi.fn(), notify: vi.fn() }) }))

vi.mock('./api', () => ({
  getFinanceSummary: vi.fn().mockResolvedValue(null),
  ...{
    getHealth: mocks.getHealth,
    getSettings: mocks.getSettings,
    getBriefing: mocks.getBriefing,
    getRequests: mocks.getRequests,
    getItems: mocks.getItems,
    getInventory: mocks.getInventory,
    getInventoryAttention: mocks.getInventoryAttention,
    getMovements: mocks.getMovements,
    getCustomers: mocks.getCustomers,
    getSuppliers: mocks.getSuppliers,
    getInsights: mocks.getInsights,
    getBills: mocks.getBills,
    getPurchases: mocks.getPurchases,
    getPayments: mocks.getPayments,
    getReminders: mocks.getReminders,

    getSalesInsights: vi.fn().mockResolvedValue({
      period_days: 7,
      total_sales_inr: 0,
      completed_bill_count: 0,
      average_bill_inr: 0,
      sales_by_day: [],
      best_selling: [],
      sales_by_category: [],
    }),

    getSalesRange: vi.fn().mockResolvedValue({
      period_days: 7,
      start: '2026-11-30',
      end: '2026-12-06',
      granularity: 'day',
      total_sales_inr: 480,
      completed_bill_count: 1,
      average_bill_inr: 480,
      tax_total_inr: 0,
      cash_sales_inr: 480,
      credit_sales_inr: 0,
      sales_by_day: [
        {
          date: '2026-11-30',
          sales_inr: 480,
          completed_bill_count: 1,
        },
      ],
      best_selling: [
        {
          product_id: 4,
          product_name: 'CPVC pipe',
          units_sold: 3,
          sales_inr: 480,
        },
      ],
      product_performance: [
        {
          product_id: 4,
          product_name: 'CPVC pipe',
          unit: 'pcs',
          units_sold: 3,
          sales_inr: 480,
          stock: 5,
        },
        {
          product_id: 5,
          product_name: 'Hose clip',
          unit: 'pcs',
          units_sold: 0,
          sales_inr: 0,
          stock: 2,
        },
      ],
      sales_by_category: [
        {
          category_id: 1,
          category_name: 'Plumbing',
          completed_bill_count: 1,
          units_sold: 3,
          sales_inr: 480,
        },
      ],
      bills: [
        {
          id: 'b1',
          bill_number: 'S-00001',
          bill_date: '2026-11-30T10:00:00+05:30',
          bill_type: 'cash',
          payment_status: 'paid',
          grand_total: 480,
          tax_total: 0,
          customer: null,
        },
      ],
    }),

    getBalances: vi.fn().mockResolvedValue({
      total_receivable_inr: 1200,
      total_payable_inr: 800,
      customers: [
        {
          id: 1,
          name: 'Murugan',
          outstanding: 1200,
          open_bills: 2,
        },
      ],
      suppliers: [
        {
          id: 3,
          name: 'Kumar',
          outstanding: 800,
          open_bills: 1,
        },
      ],
    }),

    getMonthlyReport: vi.fn().mockResolvedValue({
      period_start: '2026-12-01',
      period_end_exclusive: '2027-01-01',
      posted_sales_inr: 0,
      posted_bill_count: 0,
      customer_request_count: 0,
      fulfilled_request_count: 0,
      estimated_request_value_inr: 0,
      request_value_unknown_count: 0,
      receipt_count: 0,
      products_received: 0,
      units_received: 0,
      shortage_count: 0,
      sales_recovered_from_requests_inr: null,
      reorders_in_time_count: null,
      request_value_basis:
        'Current catalogue price; an estimate, not recorded sales revenue.',
    }),
  },

  getOrderDraft: vi.fn(),
  updateSettings: vi.fn(),
  markCalled: vi.fn(),
  undoRequest: vi.fn(),
  receiveStock: vi.fn(),
  interpret: vi.fn(),
  confirm: vi.fn(),
  cancel: vi.fn(),
  loadSampleData: vi.fn(),
  transcribeAudio: vi.fn(),
  speechRecognitionSupported: () => false,
}))

describe('main navigation', () => {
  beforeEach(() => {
    window.history.replaceState({}, '', '/')
    window.localStorage.clear()

    mocks.getHealth.mockReset().mockResolvedValue({
      ok: true,
      keys: {
        openai: false,
        groq: false,
        local_ai: false,
        google_tts: false,
      },
    })

    mocks.getSettings.mockReset().mockResolvedValue({
      shop_name: '',
      phone: '',
      address: '',
      language: 'Tamil',
      units: { quantity: 'pcs' },
    })

    mocks.getBriefing.mockReset().mockResolvedValue({
      reply_ta: '',
      reply_en: '',
      low_stock: [],
      turned_away: [],
      turned_away_value_inr: 0,
      turned_away_unknown_count: 0,
      callbacks: [],
      reorder: [],
      sales_today_inr: 0,
      sales_yesterday_inr: 0,
      sales_last_7_days: [],
      recent_activity: [],
    })

    mocks.getRequests.mockReset().mockResolvedValue([])
    mocks.getItems.mockReset().mockResolvedValue([])
    mocks.getInventory.mockReset().mockResolvedValue([])
    mocks.getInventoryAttention.mockReset().mockResolvedValue([])
    mocks.getMovements.mockReset().mockResolvedValue([])
    mocks.getCustomers.mockReset().mockResolvedValue([])
    mocks.getSuppliers.mockReset().mockResolvedValue([])

    mocks.getInsights.mockReset().mockResolvedValue({
      days: 7,
      turned_away_count: 0,
      turned_away_value_inr: 0,
      turned_away_unknown_count: 0,
      called_back_count: 0,
      called_back_value_inr: 0,
      most_asked: [],
      shortages: 0,
      deliveries: 0,
    })

    mocks.getBills.mockReset().mockResolvedValue([])
    mocks.getPurchases.mockReset().mockResolvedValue([])
    mocks.getPayments.mockReset().mockResolvedValue([])
    mocks.getReminders.mockReset().mockResolvedValue([])
  })

  it('opens Home first and exposes each requested destination', async () => {
    render(<App />)

    expect(
      await screen.findByRole('heading', {
        name: /^Good (morning|afternoon|evening)$/,
      }),
    ).toBeTruthy()

    for (const destination of ['Talk with Munshi', 'Billing', 'Items', 'Follow-ups']) {
      expect(
        within(
          screen.getByRole('navigation', { name: 'Workspace navigation' }),
        ).getByRole('button', { name: destination }),
      ).toBeTruthy()
    }

    const workspace = screen.getByRole('navigation', {
      name: 'Workspace navigation',
    })

    for (const destination of [
      'People',
      'Credit',
      'Transactions',
      'Settings',
    ]) {
      expect(
        within(workspace).getByRole('button', { name: destination }),
      ).toBeTruthy()
    }

    // Shown as sections of Items, People, Follow-ups, Settings, or the business report opened from Home.
    for (const merged of ['Catalogue', 'Product info', 'Suppliers', 'Purchasing', 'Business', 'Intelligence', 'Capital & P&L', 'Reminders', 'Import & export', 'Audit Logs']) {
      expect(within(workspace).queryByRole('button', { name: merged })).toBeNull()
    }

    expect(
      within(workspace).queryByRole('button', { name: 'Modules' }),
    ).toBeNull()
  })

  it('shows the full workspace navigation on desktop', async () => {
    render(<App />)

    const nav = screen.getByRole('navigation', {
      name: 'Workspace navigation',
    })

    expect(within(nav).getByRole('button', { name: 'Billing' })).toBeTruthy()
    expect(
      within(nav).getByRole('button', { name: 'Talk with Munshi' }),
    ).toBeTruthy()
  })

  it('opens the read-only Transactions screen from navigation', async () => {
    render(<App />)

    fireEvent.click(
      within(
        screen.getByRole('navigation', { name: 'Workspace navigation' }),
      ).getByRole('button', { name: 'Transactions' }),
    )

    expect(
      await screen.findByRole('heading', { name: 'Transactions' }),
    ).toBeTruthy()

    expect(window.location.hash).toBe('#transactions')
  })

  it('opens with the full Home screen and keeps Talk available from navigation', async () => {
    render(<App />)

    await screen.findByRole('heading', {
      name: /^Good (morning|afternoon|evening)$/,
    })

    expect(
      screen.queryByRole('dialog', { name: 'Talk to Munshi' }),
    ).toBeNull()

    expect(
      within(
        screen.getByRole('navigation', { name: 'Workspace navigation' }),
      ).getByRole('button', { name: 'Talk with Munshi' }),
    ).toBeTruthy()
  })

  it('keeps one responsive layout and does not expose unrequested appearance toggles', async () => {
    render(<App />)

    await screen.findByRole('heading', {
      name: /^Good (morning|afternoon|evening)$/,
    })

    expect(screen.queryByRole('button', { name: 'Browser' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Mobile' })).toBeNull()
    expect(
      screen.queryByRole('button', { name: /dark mode|light mode/i }),
    ).toBeNull()

    expect(
      screen.getByRole('heading', {
        name: /^Good (morning|afternoon|evening)$/,
      }),
    ).toBeTruthy()

    fireEvent.click(
      within(
        screen.getByRole('navigation', { name: 'Workspace navigation' }),
      ).getByRole('button', { name: 'Items' }),
    )

    expect(
      await screen.findByRole('heading', { name: 'Stock' }),
    ).toBeTruthy()

    expect(
      screen.queryByRole('dialog', { name: 'Talk to Munshi' }),
    ).toBeNull()
  })

  it('provides a mouse resize handle when Talk is open', async () => {
    render(<App />)

    await screen.findByRole('heading', {
      name: /^Good (morning|afternoon|evening)$/,
    })

    fireEvent.click(
      within(
        screen.getByRole('navigation', { name: 'Workspace navigation' }),
      ).getByRole('button', { name: 'Talk with Munshi' }),
    )

    expect(
      screen.getByRole('separator', { name: 'Resize Talk panel' }),
    ).toBeTruthy()

    expect(
      screen.getByRole('dialog', { name: 'Talk to Munshi' }),
    ).toBeTruthy()

    const workspace = document.querySelector('.workspace-panels')
    expect(workspace?.children[0]?.classList.contains('talk-overlay')).toBe(true)
    expect(workspace?.children[1]?.classList.contains('talk-resize-handle')).toBe(true)
    expect(workspace?.children[2]?.classList.contains('screen-content')).toBe(true)
  })

  it('resizes the two desktop panels with the mouse and enforces minimum widths', async () => {
    render(<App />)

    await screen.findByRole('heading', {
      name: /^Good (morning|afternoon|evening)$/,
    })

    fireEvent.click(
      within(
        screen.getByRole('navigation', { name: 'Workspace navigation' }),
      ).getByRole('button', { name: 'Talk with Munshi' }),
    )

    const workspace = document.querySelector(
      '.workspace-panels',
    ) as HTMLDivElement
    const divider = screen.getByRole('separator', {
      name: 'Resize Talk panel',
    })
    const appShell = document.querySelector('.app-shell')

    Object.defineProperty(workspace, 'clientWidth', {
      configurable: true,
      value: 1008,
    })

    vi.spyOn(workspace, 'getBoundingClientRect').mockReturnValue({
      x: 100,
      y: 64,
      left: 100,
      top: 64,
      right: 1108,
      bottom: 800,
      width: 1008,
      height: 736,
      toJSON: () => ({}),
    } as DOMRect)

    Object.defineProperty(divider, 'setPointerCapture', {
      configurable: true,
      value: vi.fn(),
    })

    fireEvent.pointerDown(divider, {
      pointerId: 1,
      pointerType: 'mouse',
      clientX: 854,
      buttons: 1,
    })

    // A divider position near the right edge clamps left-side Talk to 68%.
    expect(appShell?.getAttribute('style')).toContain(
      '--talk-talk-grow: 0.68',
    )
    expect(appShell?.getAttribute('style')).toContain(
      '--talk-screen-grow: 0.32',
    )

    fireEvent.pointerMove(divider, {
      pointerId: 1,
      pointerType: 'mouse',
      clientX: 354,
      buttons: 1,
    })

    // A divider position near the left edge clamps Talk to 32%.
    expect(appShell?.getAttribute('style')).toContain(
      '--talk-talk-grow: 0.32',
    )
    expect(appShell?.getAttribute('style')).toContain(
      '--talk-screen-grow: 0.68',
    )
  })

  it('does not enable keyboard resizing of the Talk divider', async () => {
    render(<App />)

    await screen.findByRole('heading', {
      name: /^Good (morning|afternoon|evening)$/,
    })

    fireEvent.click(
      within(
        screen.getByRole('navigation', { name: 'Workspace navigation' }),
      ).getByRole('button', { name: 'Talk with Munshi' }),
    )

    const divider = screen.getByRole('separator', {
      name: 'Resize Talk panel',
    })

    const appShell = document.querySelector('.app-shell')
    expect(appShell).toBeTruthy()

    const initialScreenGrow = appShell?.getAttribute('style')

    expect(divider.getAttribute('tabindex')).toBeNull()

    fireEvent.keyDown(divider, { key: 'ArrowRight' })

    expect(appShell?.getAttribute('style')).toBe(initialScreenGrow)
  })

  it('opens Talk as a split panel without navigating away from Home', async () => {
    render(<App />)

    await screen.findByRole('heading', {
      name: /^Good (morning|afternoon|evening)$/,
    })

    fireEvent.click(
      within(
        screen.getByRole('navigation', { name: 'Workspace navigation' }),
      ).getByRole('button', { name: 'Talk with Munshi' }),
    )

    expect(
      screen.getByRole('dialog', { name: 'Talk to Munshi' }),
    ).toBeTruthy()

    expect(
      screen.getByRole('heading', {
        name: /^Good (morning|afternoon|evening)$/,
      }),
    ).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Close Talk' }))

    expect(screen.queryByRole('dialog')).toBeNull()

    expect(
      screen.getByRole('heading', {
        name: /^Good (morning|afternoon|evening)$/,
      }),
    ).toBeTruthy()
  })

  it('opens Talk and starts the microphone with Shift+Space', async () => {
    render(<App />)

    await screen.findByRole('heading', {
      name: /^Good (morning|afternoon|evening)$/,
    })

    fireEvent.keyDown(window, {
      key: ' ',
      code: 'Space',
      shiftKey: true,
    })

    expect(
      screen.getByRole('dialog', { name: 'Talk to Munshi' }),
    ).toBeTruthy()

    expect(await screen.findByRole('alert')).toBeTruthy()

    expect(screen.getByRole('alert').textContent).toContain(
      'Speech recognition is not supported',
    )
  })

  it('shows Ctrl+Space as the cancel shortcut and ignores Alt+Space', async () => {
    render(<App />)

    await screen.findByRole('heading', {
      name: /^Good (morning|afternoon|evening)$/,
    })

    fireEvent.click(
      within(
        screen.getByRole('navigation', { name: 'Workspace navigation' }),
      ).getByRole('button', { name: 'Talk with Munshi' }),
    )

    expect(
      screen.getByText('Shift + Space start/stop · Ctrl + Space cancel'),
    ).toBeTruthy()

    fireEvent.keyDown(window, {
      key: ' ',
      code: 'Space',
      altKey: true,
    })

    expect(screen.queryByText(/cancelled/i)).toBeNull()
  })

  it('does not capture Shift+Space while typing', async () => {
    render(<App />)

    await screen.findByRole('heading', {
      name: /^Good (morning|afternoon|evening)$/,
    })

    fireEvent.click(
      within(
        screen.getByRole('navigation', { name: 'Workspace navigation' }),
      ).getByRole('button', { name: 'Talk with Munshi' }),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))

    const input = screen.getByLabelText('Type what happened')

    fireEvent.keyDown(input, {
      key: ' ',
      code: 'Space',
      shiftKey: true,
    })

    expect(screen.queryByRole('alert')).toBeNull()
    expect(input).toBeTruthy()
  })

  it('opens Talk from the navigation as a split panel without replacing the current page', async () => {
    render(<App />)

    await screen.findByRole('heading', {
      name: /^Good (morning|afternoon|evening)$/,
    })

    fireEvent.click(
      within(
        screen.getByRole('navigation', { name: 'Workspace navigation' }),
      ).getByRole('button', { name: 'Talk with Munshi' }),
    )

    expect(
      screen.getByRole('dialog', { name: 'Talk to Munshi' }),
    ).toBeTruthy()

    expect(
      screen.getByRole('heading', {
        name: /^Good (morning|afternoon|evening)$/,
      }),
    ).toBeTruthy()

    expect(
      within(
        screen.getByRole('navigation', { name: 'Workspace navigation' }),
      )
        .getByRole('button', { name: 'Talk with Munshi' })
        .getAttribute('aria-pressed'),
    ).toBe('true')
  })

  it('opens the business report from Home, with capital and P&L on the same screen, and keeps Talk closed', async () => {
    render(<App />)

    fireEvent.click(await screen.findByRole('button', { name: 'Business report' }))

    expect(await screen.findByRole('heading', { name: 'Capital & P&L' })).toBeTruthy()
    expect(
      within(screen.getByRole('navigation', { name: 'Workspace navigation' }))
        .getByRole('button', { name: 'Dashboard' }).getAttribute('aria-current'),
    ).toBe('page')

    expect(
      await screen.findByRole('heading', {
        name: 'Business report',
      }),
    ).toBeTruthy()

    expect(
      screen.queryByRole('dialog', { name: 'Talk to Munshi' }),
    ).toBeNull()

    expect(
      document.querySelector('.app-shell')?.classList.contains('talk-open'),
    ).toBe(false)
  })

  it('shows Settings from the main navigation', async () => {
    render(<App />)

    fireEvent.click(screen.getAllByRole('button', { name: 'Settings' })[0])

    expect(await screen.findByText('PREFERENCES & STATUS')).toBeTruthy()
  })

  it('restores a screen from a browser hash route', async () => {
    window.history.pushState(null, '', '#stock')

    render(<App />)

    expect(
      await screen.findByRole('heading', { name: 'Stock' }),
    ).toBeTruthy()
  })

  it('opens operational areas as independent screens', async () => {
    render(<App />)

    const nav = screen.getByRole('navigation', {
      name: 'Workspace navigation',
    })

    window.history.pushState(null, '', '#purchases')
    window.dispatchEvent(new PopStateEvent('popstate'))

    expect(
      await screen.findByRole('heading', { name: 'Purchases' }),
    ).toBeTruthy()

    // Purchases sit with the suppliers on the People screen, with no sub-tab row.
    expect(screen.getByRole('heading', { name: 'Suppliers' })).toBeTruthy()
    expect(within(nav).getByRole('button', { name: 'People' }).getAttribute('aria-current')).toBe('page')
    expect(screen.queryByRole('navigation', { name: 'Sections' })).toBeNull()
    expect(
      screen.queryByRole('navigation', { name: 'Shop operations' }),
    ).toBeNull()
  })

  it('keeps every screen reachable from navigation without a redundant More button', async () => {
    render(<App />)

    expect(screen.queryByRole('button', { name: 'More' })).toBeNull()

    const nav = screen.getByRole('navigation', {
      name: 'Workspace navigation',
    })

    // Requests and reminders are one screen.
    fireEvent.click(within(nav).getByRole('button', { name: 'Follow-ups' }))
    expect(await screen.findByRole('heading', { name: 'Requests' })).toBeTruthy()

    expect(
      await screen.findByRole('heading', {
        name: 'Open reminders',
      }),
    ).toBeTruthy()
  })

  it('keeps Talk open while navigation changes the business pane', async () => {
    render(<App />)

    await screen.findByRole('heading', {
      name: /^Good (morning|afternoon|evening)$/,
    })

    const nav = screen.getByRole('navigation', { name: 'Workspace navigation' })
    fireEvent.click(within(nav).getByRole('button', { name: 'Talk with Munshi' }))
    expect(screen.getByRole('dialog', { name: 'Talk to Munshi' })).toBeTruthy()

    fireEvent.click(within(nav).getByRole('button', { name: 'People' }))

    expect(screen.getByRole('dialog', { name: 'Talk to Munshi' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Customers' })).toBeTruthy()
  })

  it('opens the requested screen and closes Talk after a navigation command', async () => {
    render(<App />)
    await screen.findByRole('heading', { name: /^Good (morning|afternoon|evening)$/ })
    const nav = screen.getByRole('navigation', { name: 'Workspace navigation' })
    fireEvent.click(within(nav).getByRole('button', { name: 'Talk with Munshi' }))
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'open billing' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByRole('heading', { name: 'Sales / Billing' })).toBeTruthy()
    expect(window.location.hash).toBe('#billing')
    expect(screen.queryByRole('dialog', { name: 'Talk to Munshi' })).toBeNull()
  })



  it('tab search filters by label or everyday word, opens the first match on Enter, and says when nothing matches', async () => {
    render(<App />)
    const nav = screen.getByRole('navigation', { name: 'Workspace navigation' })
    const search = within(nav).getByRole('searchbox', { name: 'Search tabs' })
    fireEvent.change(search, { target: { value: 'udhaar' } })
    expect(within(nav).getAllByRole('button').map(button => button.textContent)).toEqual(['Credit'])
    fireEvent.keyDown(search, { key: 'Enter' })
    expect(window.location.hash).toBe('#payments-credit')
    expect((search as HTMLInputElement).value).toBe('')
    fireEvent.change(search, { target: { value: 'zzz' } })
    expect(within(nav).getByRole('status').textContent).toContain('No tab matches')
    fireEvent.keyDown(search, { key: 'Escape' })
    expect(within(nav).getAllByRole('button').length).toBe(10)
  })

  it('tab search finds a page inside a merged tab and opens that page', async () => {
    render(<App />)
    const nav = screen.getByRole('navigation', { name: 'Workspace navigation' })
    const search = within(nav).getByRole('searchbox', { name: 'Search tabs' })
    fireEvent.change(search, { target: { value: 'csv' } })
    expect(within(nav).getAllByRole('button').map(button => button.textContent)).toEqual(['Settings'])
    fireEvent.keyDown(search, { key: 'Enter' })
    expect(window.location.hash).toBe('#import-export')
    expect(within(nav).getByRole('button', { name: 'Settings' }).getAttribute('aria-current')).toBe('page')
    // The page searched for comes first on the shared screen.
    expect(document.querySelector('.stacked-screens > div')?.id).toBe('import-export')
  })
})

describe('header help', () => {
  it('has Help instead of a Settings button in the header, and Help opens the help desk', () => {
    render(<App />)
    const header = document.querySelector('.app-header') as HTMLElement
    expect(within(header).queryByRole('button', { name: /Settings/ })).toBeNull()
    fireEvent.click(within(header).getByRole('button', { name: 'Help' }))
    expect(window.location.hash).toBe('#help')
    expect(screen.getByRole('heading', { name: 'Help' })).toBeTruthy()
  })
})
