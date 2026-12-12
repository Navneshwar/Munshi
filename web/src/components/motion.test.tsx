import { act, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Tally } from './motion'

const money = (n: number) => `₹${Math.round(n)}`
const setReducedMotion = (reduced: boolean) => vi.stubGlobal('matchMedia', () => ({ matches: reduced }))

afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

describe('Tally', () => {
  it('shows the final figure at once when motion is reduced', () => {
    setReducedMotion(true)
    render(<Tally value={1200} format={money} />)
    expect(screen.getByText('₹1200')).toBeTruthy()
  })

  it('counts up from zero, tells screen readers the final figure, and ends on it', () => {
    setReducedMotion(false)
    vi.useFakeTimers()
    render(<Tally value={1200} format={money} />)
    expect(document.querySelector('[aria-hidden="true"]')?.textContent).toBe('₹0')
    expect(document.querySelector('.sr-only')?.textContent).toBe('₹1200')
    act(() => { vi.advanceTimersByTime(1000) })
    expect(screen.getByText('₹1200')).toBeTruthy()
    expect(document.querySelector('.sr-only')).toBeNull()
  })
})
