import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import People from './People'

const mocks = vi.hoisted(() => ({ getCustomers: vi.fn(), getSuppliers: vi.fn(), createCustomer: vi.fn(), createSupplier: vi.fn(), updateCustomer: vi.fn(), updateSupplier: vi.fn() }))
vi.mock('../api', async importOriginal => ({
  ...await importOriginal<typeof import('../api')>(),
  getCustomers: mocks.getCustomers, getSuppliers: mocks.getSuppliers,
  createCustomer: mocks.createCustomer, createSupplier: mocks.createSupplier,
  updateCustomer: mocks.updateCustomer, updateSupplier: mocks.updateSupplier,
}))

describe('People directory', () => {
  beforeEach(() => {
    mocks.getCustomers.mockReset().mockResolvedValue([]); mocks.getSuppliers.mockReset().mockResolvedValue([])
    mocks.createCustomer.mockReset().mockResolvedValue({ id: 2, name: 'Murugan', phone: '919800000001', requests: [] })
    mocks.createSupplier.mockReset().mockResolvedValue({ id: 3, name: 'Ravi', whatsapp: '919000000001', items: [] })
    mocks.updateCustomer.mockReset(); mocks.updateSupplier.mockReset()
  })

  it('adds customers through the customer API and displays the no-delete contract limit', async () => {
    render(<People />)
    await screen.findByText('No customers found.')
    expect(screen.getByText(/no customer or supplier delete endpoint/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '＋ Add customer' }))
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Murugan' } })
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '919800000001' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(mocks.createCustomer).toHaveBeenCalledWith({ name: 'Murugan', phone: '919800000001' }))
  })

  it('uses supplier fields and supplier API independently', async () => {
    render(<People />)
    fireEvent.click(screen.getByRole('button', { name: 'Suppliers' }))
    await screen.findByText('No suppliers found.')
    fireEvent.click(screen.getByRole('button', { name: '＋ Add supplier' }))
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Ravi' } })
    fireEvent.change(screen.getByLabelText('WhatsApp'), { target: { value: '919000000001' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(mocks.createSupplier).toHaveBeenCalledWith({ name: 'Ravi', whatsapp: '919000000001' }))
    expect(mocks.createCustomer).not.toHaveBeenCalled()
  })
})
