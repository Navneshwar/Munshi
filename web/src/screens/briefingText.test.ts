import { expect, it } from 'vitest'
import { briefingText } from './Dashboard'
import type { Briefing } from '../api'

it('writes the morning briefing as one WhatsApp message with only real numbers', () => {
  const briefing = { reply_ta: '', reply_en: '', sales_today_inr: 1200, turned_away: [{}], turned_away_value_inr: 300, turned_away_unknown_count: 1,
    callbacks: [{ customer: 'Ravi', item: 'Anchor bolt' }], low_stock: [{ label: 'PVC elbow 3/4 inch', total: 2, unit: 'pcs' }],
    reorder: [{ supplier: 'Kumar Traders', lines: [{ label: 'PVC elbow 3/4 inch', qty: 8, unit: 'pcs' }] }] } as unknown as Briefing
  const text = briefingText(briefing, 'Murugan Hardware')
  expect(text).toContain('Munshi briefing: Murugan Hardware')
  expect(text).toContain('Customers turned away: 1')
  expect(text).toContain('1 unpriced')
  expect(text).toContain('Call back (stock arrived): Ravi - Anchor bolt')
  expect(text).toContain('Low stock: PVC elbow 3/4 inch (2 pcs)')
  expect(text).toContain('Order from Kumar Traders: PVC elbow 3/4 inch 8 pcs')
})
