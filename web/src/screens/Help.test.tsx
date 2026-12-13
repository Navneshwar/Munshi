import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import Help from './Help'
import Tutorial, { tourDone, tourSteps } from '../components/Tutorial'
import { InfoTip } from '../components/ui'
import { applyTheme, getTheme } from '../theme'

afterEach(() => { localStorage.clear(); delete document.documentElement.dataset.theme })

it('searches help and starts the tour', () => {
  const start = vi.fn()
  render(<Help onStartTour={start} onBack={() => {}} />)
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search help' }), { target: { value: 'undo' } })
  expect(screen.getByText('How do I undo a turned-away request?')).toBeTruthy()
  expect(screen.queryByText('Do I have to speak Tamil?')).toBeNull()
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search help' }), { target: { value: 'zzzz' } })
  expect(screen.getByText(/No help matches/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Start the tour' }))
  expect(start).toHaveBeenCalledOnce()
})

it('walks through the tour, can jump to a screen, and remembers it was finished', () => {
  const go = vi.fn(); const close = vi.fn()
  render(<Tutorial onClose={close} onGo={go} />)
  expect(screen.getByText(`Welcome to Munshi (1 of ${tourSteps.length})`)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Next' }))
  fireEvent.click(screen.getByRole('button', { name: 'Show me' }))
  expect(go).toHaveBeenCalledWith('Talk')
  for (let step = 2; step < tourSteps.length; step++) fireEvent.click(screen.getByRole('button', { name: 'Next' }))
  fireEvent.click(screen.getByRole('button', { name: 'Finish' }))
  expect(close).toHaveBeenCalledOnce()
  expect(tourDone()).toBe(true)
})

it('shows an info tip on tap', () => {
  render(<InfoTip text="Items at or below the reorder level." />)
  const tip = screen.getByRole('tooltip', { hidden: true })
  expect(tip.className).not.toContain('open')
  fireEvent.click(screen.getByRole('button', { name: 'What is this?' }))
  expect(tip.className).toContain('open')
})

it('applies and remembers a colour theme, ignoring unknown saved values', () => {
  expect(getTheme()).toBe('forest')
  applyTheme('ocean')
  expect(document.documentElement.dataset.theme).toBe('ocean')
  expect(getTheme()).toBe('ocean')
  localStorage.setItem('munshi.theme', 'neon')
  expect(getTheme()).toBe('forest')
})
