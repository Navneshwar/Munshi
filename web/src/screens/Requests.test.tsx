import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Requests from './Requests'

const mocks = vi.hoisted(() => ({ getRequests: vi.fn(), markCalled: vi.fn(), undoRequest: vi.fn() }))

vi.mock('../api', async importOriginal => ({
  ...await importOriginal<typeof import('../api')>(),
  getRequests: mocks.getRequests,
  markCalled: mocks.markCalled,
  undoRequest: mocks.undoRequest,
}))

const waiting = {
  id: 3, customer: 'Murugan', customer_phone: '919800000001', item_id: 12, item: 'Truck air filter', size: null,
  count: 1, value_inr: 850, status: 'waiting' as const, created_at: new Date().toISOString(), arrived_at: null, called_at: null,
}

describe('Requests', () => {
  beforeEach(() => {
    mocks.getRequests.mockReset().mockResolvedValueOnce([waiting]).mockResolvedValueOnce([{ ...waiting, status: 'called', called_at: new Date().toISOString() }])
    mocks.markCalled.mockReset().mockResolvedValue({ ...waiting, status: 'called' })
    mocks.undoRequest.mockReset()
  })

  it('marks a customer as called and refreshes request status', async () => {
    render(<Requests />)
    expect(await screen.findByText('Truck air filter')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Mark called' }))

    await waitFor(() => expect(mocks.markCalled).toHaveBeenCalledWith(3))
    expect(await screen.findByText('called')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Mark called' })).toBeNull()
  })
})
