import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Requests from './Requests'

const mocks = vi.hoisted(() => ({ getRequests: vi.fn(), markCalled: vi.fn(), undoRequest: vi.fn(), updateRequestStatus: vi.fn() }))

vi.mock('../api', async importOriginal => ({
  ...await importOriginal<typeof import('../api')>(),
  getRequests: mocks.getRequests,
  markCalled: mocks.markCalled,
  undoRequest: mocks.undoRequest,
  updateRequestStatus: mocks.updateRequestStatus,
}))

const waiting = {
  id: 3, customer: 'Murugan', customer_phone: '919800000001', item_id: 12, item: 'Truck air filter', size: null,
  count: 1, value_inr: 850, status: 'waiting' as const, created_at: new Date().toISOString(), arrived_at: null, called_at: null,
}

describe('Requests', () => {
  beforeEach(() => {
    mocks.getRequests.mockReset().mockResolvedValueOnce([waiting]).mockResolvedValueOnce([{ ...waiting, status: 'arrived', arrived_at: new Date().toISOString() }])
    mocks.markCalled.mockReset().mockResolvedValue({ ...waiting, status: 'called' })
    mocks.updateRequestStatus.mockReset().mockResolvedValue({ ...waiting, status: 'arrived' })
    mocks.undoRequest.mockReset()
  })

  it('marks a waiting request arrived before sending a WhatsApp update', async () => {
    render(<Requests />)
    expect(await screen.findByText('Truck air filter')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Mark arrived' }))

    await waitFor(() => expect(mocks.updateRequestStatus).toHaveBeenCalledWith(3, 'arrived'))
    expect(await screen.findByText('arrived')).toBeTruthy()
  })

  it('shows a request loading error', async () => {
    mocks.getRequests.mockReset().mockRejectedValueOnce(new Error('Service unavailable'))
    render(<Requests />)

    expect((await screen.findByRole('alert')).textContent).toContain('Service unavailable')
  })

  it('drafts a WhatsApp message and waits for explicit sent confirmation', async () => {
    mocks.getRequests.mockReset()
      .mockResolvedValueOnce([{ ...waiting, status: 'arrived', arrived_at: new Date().toISOString() }])
      .mockResolvedValueOnce([{ ...waiting, status: 'called', called_at: new Date().toISOString() }])
    render(<Requests />)

    expect((await screen.findByText(/Truck air filter is now available/)).textContent).toContain('collect it')
    const sendLink = screen.getByRole('link', { name: 'Send on WhatsApp' })
    expect(sendLink.getAttribute('href')).toContain('https://wa.me/919800000001?text=')
    expect((screen.getByRole('button', { name: 'Sent' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(sendLink)
    fireEvent.click(screen.getByRole('button', { name: 'Sent' }))
    await waitFor(() => expect(mocks.markCalled).toHaveBeenCalledWith(waiting.id))
  })
})
