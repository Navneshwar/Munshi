import { describe, expect, it } from 'vitest'
import { navigationTarget } from './navigation'

describe('voice navigation', () => {
  it.each([
    ['Open billing', 'Billing'], ['please open the billing tab please!', 'Billing'],
    ['Munshi, show inventory.', 'Stock'], ['go to dashboard', 'Home'],
    ['switch to customers', 'Customers'], ['open suppliers', 'Suppliers'],
    ['open purchases', 'Purchases'], ['open payments', 'Payments & credit'],
    ['open profit and loss', 'Finance'], ['open transactions', 'Transactions'],
    ['open catalogue', 'Catalogue'], ['show product information', 'Product information'],
    ['open import and export', 'Import & export'], ['open audit logs', 'Audit logs'],
    ['open reports', 'Intelligence'], ['open follow-ups', 'Requests'],
    ['show reminders', 'Reminders'], ['open help', 'Help'], ['open talk', 'Talk'],
    ['Settings open pannu', 'Settings'], ['billing page ku po', 'Billing'],
    ['stock kaattu', 'Stock'], ['பில்லிங் திற', 'Billing'], ['முகப்பு காட்டு', 'Home'],
  ])('routes %s to %s', (sentence, expected) => {
    expect(navigationTarget(sentence)).toBe(expected)
  })

  it.each([
    'show stock of M8 Bolt', 'show sales today', 'show customers who owe money',
    'open billing and sell two bolts', 'add a customer', 'move five bolts to showcase',
    'show my capital balance', 'pay supplier Ravi 500', 'open an unknown page', '',
  ])('leaves %s on the normal counter path', sentence => {
    expect(navigationTarget(sentence)).toBeNull()
  })
})
