import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { LineChart } from './charts'

describe('LineChart date labels', () => {
  it('marks every other label as minor, never the first or last, so narrow charts can hide them', () => {
    const points = Array.from({ length: 7 }, (_, i) => ({ date: `2026-12-0${i + 1}`, value: i * 100 }))
    const { container } = render(<LineChart title="Sales" unit={{ kind: 'inr' }} points={points} />)
    const labels = [...container.querySelectorAll('.line-chart-xaxis span')]
    expect(labels).toHaveLength(7)
    expect(labels.map(label => label.classList.contains('minor'))).toEqual([false, true, false, true, false, true, false])
  })
})
