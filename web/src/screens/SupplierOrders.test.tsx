import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import SupplierOrders from './SupplierOrders'

const mocks = vi.hoisted(() => ({ getOrderDraft: vi.fn() }))

vi.mock('../api', () => ({ getOrderDraft: mocks.getOrderDraft }))

const order = (supplier_id: number, supplier: string) => ({ supplier_id, supplier, whatsapp: '919000000001', lines: [] })

describe('Supplier orders', () => {
  beforeEach(() => {
    mocks.getOrderDraft.mockReset().mockResolvedValue({
      supplier: 'Ravi', text: 'Vanakkam Ravi, order:\n1. Anchor bolt 10 mm - 5 box\n- Munshi',
      lines: [], wa_link: 'https://wa.me/919000000001?text=sample',
    })
  })

  it('previews the returned draft and waits for explicit WhatsApp send confirmation', async () => {
    render(<SupplierOrders orders={[order(2, 'Ravi')]} />)
    fireEvent.click(screen.getByRole('button', { name: 'Send on WhatsApp' }))

    expect(await screen.findByText(/Vanakkam Ravi, order:/)).toBeTruthy()
    const link = screen.getByRole('link', { name: 'Send on WhatsApp' })
    expect(link.getAttribute('href')).toBe('https://wa.me/919000000001?text=sample')
    expect((screen.getByRole('button', { name: 'I sent it' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(link)
    fireEvent.click(screen.getByRole('button', { name: 'I sent it' }))
    expect(screen.getByRole('button', { name: 'Marked sent' })).toBeTruthy()
    expect(link.getAttribute('target')).toBe('_blank')
  })

  it('shows three suppliers until View more is pressed', () => {
    render(<SupplierOrders orders={[order(1, 'Ravi'), order(2, 'Selvam'), order(3, 'Kumar'), order(4, 'Mani')]} />)
    expect(screen.getAllByRole('button', { name: 'Send on WhatsApp' })).toHaveLength(3)
    fireEvent.click(screen.getByRole('button', { name: 'View more (1)' }))
    expect(screen.getAllByRole('button', { name: 'Send on WhatsApp' })).toHaveLength(4)
  })
})
