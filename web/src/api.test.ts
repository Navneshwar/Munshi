import { describe, expect, it } from 'vitest'
import { parseApiDate } from './api'

describe('API timestamps', () => {
  it('treats timezone-free backend timestamps as UTC', () => {
    expect(parseApiDate('2026-11-28T08:04:24').toISOString()).toBe('2026-11-28T08:04:24.000Z')
  })

  it('preserves timestamps that already include a timezone', () => {
    expect(parseApiDate('2026-11-28T08:04:24+05:30').toISOString()).toBe('2026-11-28T02:34:24.000Z')
  })
})
