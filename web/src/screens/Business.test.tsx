import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Business from './Business'

const mocks = vi.hoisted(() => ({ getCustomers: vi.fn(), getSuppliers: vi.fn(), getInsights: vi.fn(), getSalesInsights: vi.fn() }))

vi.mock('../api', () => ({ getCustomers: mocks.getCustomers, getSuppliers: mocks.getSuppliers, getInsights: mocks.getInsights, getSalesInsights: mocks.getSalesInsights }))

describe('Business section', () => {
  beforeEach(() => {
    mocks.getInsights.mockReset().mockResolvedValue({ days: 7, turned_away_count: 3, turned_away_value_inr: 2550, turned_away_unknown_count: 1, called_back_count: 1, called_back_value_inr: 1700, most_asked: [{ item: 'Truck air filter', count: 3 }], shortages: 2, deliveries: 1 })
    mocks.getSalesInsights.mockReset().mockResolvedValue({ period_days: 7, total_sales_inr: 480, completed_bill_count: 1, average_bill_inr: 480, sales_by_day: [{ date: '2026-11-30', sales_inr: 480, completed_bill_count: 1 }], best_selling: [{ product_id: 4, product_name: 'CPVC pipe', units_sold: 3, sales_inr: 480 }], sales_by_category: [{ category_id: 1, category_name: 'Plumbing', completed_bill_count: 1, units_sold: 3, sales_inr: 480 }] })
    mocks.getCustomers.mockReset().mockResolvedValue([{
      id: 1, name: 'Murugan', phone: '+919800000001', requests: [{ id: 2, item: 'Truck air filter', size: null, count: 1, status: 'waiting' }],
    }])
    mocks.getSuppliers.mockReset().mockResolvedValue([{
      id: 3, name: 'Kumar', whatsapp: '919000000003', items: [{ id: 4, label: 'Truck air filter', total: 0, unit: 'pcs', low: true }],
    }])
  })

  it('shows contact details and their related records', async () => {
    render(<Business />)
    fireEvent.click(screen.getByRole('button', { name: 'Customers & suppliers' }))

    expect(await screen.findByText('Murugan')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Call' }).getAttribute('href')).toBe('tel:+919800000001')
    expect(screen.getByText(/Truck air filter · 1 · waiting/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Suppliers' }))

    expect(await screen.findByText('Kumar')).toBeTruthy()
    expect(screen.getByText('WhatsApp: +919000000003')).toBeTruthy()
    expect(screen.getByText('Truck air filter · 0 pcs · Low stock')).toBeTruthy()
  })

  it('shows insights counted from shop records', async () => {
    render(<Business />)

    fireEvent.click(screen.getByRole('button', { name: 'Demand insights' }))
    expect(await screen.findByText('₹2550')).toBeTruthy()
    expect(screen.getByText('3 requests')).toBeTruthy()
    expect(screen.getByText('Truck air filter × 3')).toBeTruthy()
    expect(screen.getByText('Value is not known for 1 request.')).toBeTruthy()
  })

  it('shows sales only from posted bills and supports selecting a period', async () => {
    render(<Business />)
    expect((await screen.findAllByText('₹480')).length).toBeGreaterThan(0)
    expect(screen.getByText('CPVC pipe')).toBeTruthy()
    expect(screen.getByText('Sales by category')).toBeTruthy()
    expect(screen.getByText('Plumbing')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Sales period'), { target: { value: '30' } })
    expect(await screen.findByRole('option', { name: 'Last 30 days' })).toBeTruthy()
    expect(mocks.getSalesInsights).toHaveBeenLastCalledWith(30)
  })

  it('reports contact API failures', async () => {
    mocks.getCustomers.mockRejectedValueOnce(new Error('Service unavailable'))
    render(<Business />)
    fireEvent.click(screen.getByRole('button', { name: 'Customers & suppliers' }))

    expect((await screen.findByRole('alert')).textContent).toContain('Service unavailable')
  })
})
