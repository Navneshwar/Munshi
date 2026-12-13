import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import People from './People'
vi.mock('../components/DialogProvider', () => ({ useDialogs: () => ({ confirm: vi.fn().mockResolvedValue(true), prompt: vi.fn(), notify: vi.fn() }) }))

const mocks = vi.hoisted(() => ({ getCustomers: vi.fn(), getSuppliers: vi.fn(), createCustomer: vi.fn(), createSupplier: vi.fn(), updateCustomer: vi.fn(), updateSupplier: vi.fn(), deleteCustomer: vi.fn(), deleteSupplier: vi.fn() }))
vi.mock('../api', async importOriginal => ({
  ...await importOriginal<typeof import('../api')>(), getBalances: vi.fn().mockResolvedValue({ total_receivable_inr: 1200, total_payable_inr: 800, customers: [{ id: 1, name: 'Murugan', outstanding: 1200, open_bills: 2 }], suppliers: [{ id: 3, name: 'Kumar', outstanding: 800, open_bills: 1 }] }),
  getCustomers: mocks.getCustomers, getSuppliers: mocks.getSuppliers,
  createCustomer: mocks.createCustomer, createSupplier: mocks.createSupplier,
  updateCustomer: mocks.updateCustomer, updateSupplier: mocks.updateSupplier,
  deleteCustomer: mocks.deleteCustomer, deleteSupplier: mocks.deleteSupplier,
}))

describe('People directory', () => {
  afterEach(() => vi.restoreAllMocks())

  beforeEach(() => {
    mocks.getCustomers.mockReset().mockResolvedValue([]); mocks.getSuppliers.mockReset().mockResolvedValue([])
    mocks.createCustomer.mockReset().mockResolvedValue({ id: 2, name: 'Murugan', phone: '919800000001', requests: [] })
    mocks.createSupplier.mockReset().mockResolvedValue({ id: 3, name: 'Ravi', whatsapp: '919000000001', items: [] })
    mocks.updateCustomer.mockReset(); mocks.updateSupplier.mockReset()
    mocks.deleteCustomer.mockReset().mockResolvedValue({ disabled: true, kind: 'customer', id: 2 })
    mocks.deleteSupplier.mockReset().mockResolvedValue({ disabled: true, kind: 'supplier', id: 3 })
  })

  it('adds customers through the customer API', async () => {
    render(<People />)
    await screen.findByText('No customers found.')
    fireEvent.click(screen.getByRole('button', { name: '＋ Add customer' }))
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Murugan' } })
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '919800000001' } })
    fireEvent.click(screen.getByLabelText('Customer agreed to be called or messaged on this number'))
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(mocks.createCustomer).toHaveBeenCalledWith({ name: 'Murugan', phone: '919800000001', phone_consent: true }))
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

  it('confirms customer deactivation and removes the inactive contact from the list', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    mocks.getCustomers.mockResolvedValue([{ id: 2, name: 'Murugan', phone: null, requests: [] }])
    render(<People />)
    fireEvent.click(await screen.findByRole('button', { name: 'Deactivate Murugan' }))
    await waitFor(() => expect(mocks.deleteCustomer).toHaveBeenCalledWith(2))
    expect(screen.queryByRole('button', { name: 'Deactivate Murugan' })).toBeNull()
  })

  it('confirms supplier deactivation and removes the inactive supplier from the list', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    mocks.getSuppliers.mockResolvedValue([{ id: 3, name: 'Ravi', whatsapp: '', items: [] }])
    render(<People />)
    fireEvent.click(screen.getByRole('button', { name: 'Suppliers' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Deactivate Ravi' }))
    await waitFor(() => expect(mocks.deleteSupplier).toHaveBeenCalledWith(3))
    expect(screen.queryByRole('button', { name: 'Deactivate Ravi' })).toBeNull()
  })

  it('filters the list as you type, without a Search button', async () => {
    mocks.getCustomers.mockResolvedValue([{ id: 1, name: 'Murugan', phone: null, requests: [] }, { id: 2, name: 'Selvi', phone: null, requests: [] }])
    render(<People />)
    await screen.findByText('Selvi')
    fireEvent.change(screen.getByLabelText('Search customers'), { target: { value: 'mur' } })
    expect(screen.queryByText('Selvi')).toBeNull()
    expect(screen.getByText('Murugan')).toBeTruthy()
  })
})
