import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import Help from './Help'
import Tutorial, { cardPosition, tourDone, tourSteps } from '../components/Tutorial'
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

it('walks through the spotlight tour, opens each screen behind it, and remembers it was finished', () => {
  const go = vi.fn(); const close = vi.fn()
  const tab = document.createElement('button')
  tab.dataset.tour = 'Requests'
  tab.getBoundingClientRect = () => ({ top: 200, left: 20, width: 180, height: 48, right: 200, bottom: 248, x: 20, y: 200, toJSON: () => ({}) })
  document.body.append(tab)
  render(<Tutorial onClose={close} onGo={go} />)
  expect(screen.getByRole('heading', { name: 'Welcome to Munshi' })).toBeTruthy()
  expect(document.querySelector('.tour-spot')).toBeNull() // nothing to point at: centred card, whole page dimmed
  fireEvent.click(screen.getByRole('button', { name: 'Next' }))
  fireEvent.click(screen.getByRole('button', { name: 'Next' }))
  expect(go).toHaveBeenLastCalledWith('Requests')
  const spot = document.querySelector<HTMLElement>('.tour-spot')!
  expect([spot.style.top, spot.style.left, spot.style.width]).toEqual(['194px', '14px', '192px'])
  fireEvent.keyDown(window, { key: 'ArrowLeft' })
  expect(screen.getByRole('heading', { name: 'Talk to Munshi' })).toBeTruthy()
  for (let step = 1; step < tourSteps.length - 1; step++) fireEvent.click(screen.getByRole('button', { name: 'Next' }))
  fireEvent.click(screen.getByRole('button', { name: 'Finish' }))
  expect(close).toHaveBeenCalledOnce()
  expect(tourDone()).toBe(true)
  tab.remove()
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

it('keeps the tour card fully on screen beside, below or above the highlighted tab', () => {
  const desktop = { width: 1536, height: 730 }
  // Side menu entry low on a short screen: card to the right, pulled up so its bottom stays visible.
  expect(cardPosition({ top: 360, left: 0, width: 220, height: 48 }, 420, desktop)).toMatchObject({ left: 234, top: 294 })
  const phone = { width: 390, height: 844 }
  // Phone tab strip near the top: card below the tab, inside a 16px gutter.
  expect(cardPosition({ top: 90, left: 300, width: 80, height: 56 }, 400, phone)).toMatchObject({ width: 340, left: 34, top: 160 })
  // Header button at the bottom of a short phone screen: card above it.
  expect(cardPosition({ top: 600, left: 10, width: 80, height: 56 }, 400, { width: 390, height: 700 })).toMatchObject({ top: 186 })
})
