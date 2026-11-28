import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Today from './Today'

const mocks = vi.hoisted(() => ({ getBriefing: vi.fn(), getOrderDraft: vi.fn() }))

vi.mock('../api', () => ({ getBriefing: mocks.getBriefing, getOrderDraft: mocks.getOrderDraft }))

describe('Today supplier orders', () => {
  beforeEach(() => {
    mocks.getBriefing.mockReset().mockResolvedValue({
      reply_ta: 'Vanakkam', reply_en: 'Good morning.', low_stock: [], turned_away: [], turned_away_value_inr: 0,
      turned_away_unknown_count: 0, callbacks: [], reorder: [{ supplier_id: 2, supplier: 'Ravi', whatsapp: '919000000001', lines: [] }],
    })
    mocks.getOrderDraft.mockReset().mockResolvedValue({
      supplier: 'Ravi', text: 'Vanakkam Ravi, order:\n1. Anchor bolt 10 mm - 5 box\n- Munshi',
      lines: [], wa_link: 'https://wa.me/919000000001?text=sample',
    })
  })

  it('previews the returned draft and waits for an explicit WhatsApp click', async () => {
    render(<Today />)
    fireEvent.click(await screen.findByRole('button', { name: 'Review WhatsApp draft' }))

    expect(await screen.findByText(/Vanakkam Ravi, order:/)).toBeTruthy()
    const link = screen.getByRole('link', { name: 'Open WhatsApp' })
    expect(link.getAttribute('href')).toBe('https://wa.me/919000000001?text=sample')
    expect(link.getAttribute('target')).toBe('_blank')
  })

  it('shows a retryable briefing error', async () => {
    mocks.getBriefing.mockReset().mockRejectedValueOnce(new Error('Service unavailable'))
    render(<Today />)

    expect((await screen.findByRole('alert')).textContent).toContain('Service unavailable')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy()
  })
})
