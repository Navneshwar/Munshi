import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Stock from './Stock'

const mocks = vi.hoisted(() => ({ getItems: vi.fn(), receiveStock: vi.fn() }))

vi.mock('../api', () => ({
  getItems: mocks.getItems,
  receiveStock: mocks.receiveStock,
}))

describe('Stock receiving', () => {
  beforeEach(() => {
    mocks.getItems.mockReset()
    mocks.receiveStock.mockReset()
    mocks.getItems.mockResolvedValue([{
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
    render(<Stock />)
    await screen.findByRole('option', { name: 'Truck air filter' })
    fireEvent.change(screen.getByLabelText('Item'), { target: { value: '11' } })
    fireEvent.change(screen.getByLabelText('Quantity'), { target: { value: '4' } })
    fireEvent.click(screen.getByRole('button', { name: 'Receive stock' }))

    await waitFor(() => expect(mocks.receiveStock).toHaveBeenCalledWith(11, 4, 'godown'))
    expect(await screen.findByText(/Customers to call/)).toBeTruthy()
    expect(screen.getByText(/The requested filter has arrived\. Please call\./)).toBeTruthy()
  })

  it('shows a receive error without losing inventory', async () => {
    mocks.receiveStock.mockRejectedValueOnce(new Error('Invalid quantity'))
    render(<Stock />)
    await screen.findByRole('option', { name: 'Truck air filter' })
    fireEvent.change(screen.getByLabelText('Item'), { target: { value: '11' } })
    fireEvent.change(screen.getByLabelText('Quantity'), { target: { value: '4' } })
    fireEvent.click(screen.getByRole('button', { name: 'Receive stock' }))

    expect((await screen.findByRole('alert')).textContent).toContain('Invalid quantity')
    expect(screen.getByRole('option', { name: 'Truck air filter' })).toBeTruthy()
  })
})
