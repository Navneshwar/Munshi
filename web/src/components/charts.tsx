import { useState } from 'react'
import { money } from './ui'

// Shared line-and-dot charts. Every chart names its unit on the axis and in each tooltip.
export type Point = { date: string; value: number }
export type Unit = { kind: 'inr' } | { kind: 'count'; label: string }

const day = (key: string) => new Date(`${key.slice(0, 10)}T12:00:00`)
const compact = (value: number) => value >= 100000 ? `${+(value / 100000).toFixed(2)}L` : value >= 1000 ? `${+(value / 1000).toFixed(1)}k` : `${+value.toFixed(2)}`
export const formatValue = (value: number, unit: Unit) => unit.kind === 'inr' ? money(value) : `${+value.toFixed(3)} ${unit.label}`
const tick = (value: number, unit: Unit) => unit.kind === 'inr' ? `₹${compact(value)}` : compact(value)
export const pointLabel = (key: string, granularity: 'day' | 'month') => granularity === 'month'
  ? day(key).toLocaleDateString('en-IN', { month: 'short', year: 'numeric' })
  : day(key).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })

// A round step so the y axis reads 0, step, 2×step, 3×step, 4×step.
function niceStep(max: number) {
  const raw = Math.max(max, 1) / 4
  const power = 10 ** Math.floor(Math.log10(raw))
  return [1, 2, 2.5, 5, 10].map(n => n * power).find(n => n >= raw) ?? raw
}

export function LineChart({ points, unit, granularity = 'day', title, reveal = false }: { points: Point[]; unit: Unit; granularity?: 'day' | 'month'; title: string; reveal?: boolean }) {
  const [active, setActive] = useState<number | null>(null)
  if (!points.length) return <p className="empty-note">No data for this period.</p>
  const step = niceStep(Math.max(0, ...points.map(p => p.value)))
  const x = (i: number) => points.length > 1 ? 3 + 94 * i / (points.length - 1) : 50
  const y = (value: number) => 100 - value / (4 * step) * 100
  const line = points.map((p, i) => `${x(i)},${y(p.value)}`).join(' ')
  const every = Math.max(1, Math.ceil(points.length / 8))
  const shown = points.map((_, i) => i % every === 0 || i === points.length - 1)
  // Every other shown label (never the first or last) is "minor"; CSS hides minor labels when the chart is narrow.
  const minor = (i: number) => i > 0 && i < points.length - 1 && shown.slice(0, i).filter(Boolean).length % 2 === 1
  const current = active === null ? null : points[active]
  const yTitle = unit.kind === 'inr' ? 'Amount (₹)' : `Quantity (${unit.label})`
  return <figure className={`line-chart${reveal ? ' reveal' : ''}`} aria-label={title}>
    <div className="line-chart-grid">
      <div className="line-chart-ytitle">{yTitle}</div>
      <div className="line-chart-yaxis" aria-hidden="true">{[4, 3, 2, 1, 0].map(n => <span key={n} style={{ top: `${100 - n * 25}%` }}>{tick(n * step, unit)}</span>)}</div>
      <div className="line-chart-plot" onMouseLeave={() => setActive(null)}>
        {[0, 25, 50, 75, 100].map(n => <div key={n} className="line-chart-rule" style={{ top: `${n}%` }} />)}
        <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
          <polygon points={`${x(0)},100 ${line} ${x(points.length - 1)},100`} style={{ fill: 'var(--color-mint)' }} fillOpacity=".8" />
          <polyline points={line} vectorEffect="non-scaling-stroke" fill="none" style={{ stroke: 'var(--color-brand-2)' }} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        </svg>
        {points.map((p, i) => <button key={p.date} type="button" className={`line-chart-dot ${active === i ? 'active' : ''}`} aria-label={`${pointLabel(p.date, granularity)}: ${formatValue(p.value, unit)}`}
          style={{ left: `${x(i)}%`, top: `${y(p.value)}%`, '--i': i } as React.CSSProperties} onMouseEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(null)} onClick={() => setActive(i)}><span /></button>)}
        {current && <div role="status" className="line-chart-tip" style={{ left: `clamp(48px, ${x(active!)}%, calc(100% - 48px))`, top: `${y(current.value)}%`, transform: y(current.value) > 36 ? 'translate(-50%, calc(-100% - 12px))' : 'translate(-50%, 14px)' }}><div>{pointLabel(current.date, granularity)}</div><strong>{formatValue(current.value, unit)}</strong></div>}
      </div>
      <div />
      <div />
      <div className="line-chart-xaxis" aria-hidden="true">{points.map((p, i) => shown[i] ? <span key={p.date} className={minor(i) ? 'minor' : undefined} style={{ left: `${x(i)}%` }}>{pointLabel(p.date, granularity)}</span> : null)}</div>
    </div>
    <figcaption className="line-chart-xtitle">{granularity === 'month' ? 'Month' : 'Date'}</figcaption>
  </figure>
}

// Ranked values as a dot on a thin line (a lollipop chart); the unit is in the heading and after each value.
export function DotList({ rows, unit, label }: { rows: { name: string; value: number; note?: string }[]; unit: Unit; label: string }) {
  if (!rows.length) return <p className="empty-note">No data for this period.</p>
  const max = Math.max(1, ...rows.map(row => row.value))
  return <div className="dot-list" role="list" aria-label={`${label} (${unit.kind === 'inr' ? '₹' : unit.label})`}>
    <div className="dot-list-unit">{unit.kind === 'inr' ? 'Amount (₹)' : `Quantity (${unit.label})`}</div>
    {rows.map(row => <div className="dot-row" role="listitem" key={row.name}><span className="dot-name" title={row.name}>{row.name}</span><span className="dot-track"><span className="dot-stem" style={{ width: `${Math.max(1, row.value / max * 100)}%` }}><span className="dot-head" /></span></span><span className="dot-value">{formatValue(row.value, unit)}{row.note ? ` · ${row.note}` : ''}</span></div>)}
  </div>
}

export const periods = ['Today', 'Yesterday', 'Weekly', 'Monthly', 'Annual', 'Custom'] as const
export type Period = typeof periods[number]
const key = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const shift = (d: Date, days: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + days)

// Turns a period choice into an inclusive start/end date pair (shop dates); never later than today.
export function periodRange(period: Period, reference: string, year: number, custom: [string, string]): [string, string] {
  const [start, end] = rawRange(period, reference, year, custom)
  const today = key(new Date())
  return [start, end > today ? today : end]
}

function rawRange(period: Period, reference: string, year: number, custom: [string, string]): [string, string] {
  const today = new Date()
  const anchor = reference ? day(reference) : today
  if (period === 'Today') return [key(today), key(today)]
  if (period === 'Yesterday') return [key(shift(today, -1)), key(shift(today, -1))]
  if (period === 'Weekly') { const monday = shift(anchor, -((anchor.getDay() + 6) % 7)); return [key(monday), key(shift(monday, 6))] }
  if (period === 'Monthly') return [key(new Date(anchor.getFullYear(), anchor.getMonth(), 1)), key(new Date(anchor.getFullYear(), anchor.getMonth() + 1, 0))]
  if (period === 'Annual') return [`${year}-01-01`, `${year}-12-31`]
  return custom
}

export function PeriodPicker({ value, onChange }: { value: { period: Period; reference: string; year: number; custom: [string, string] }; onChange: (next: { period: Period; reference: string; year: number; custom: [string, string] }) => void }) {
  const today = key(new Date())
  const years = Array.from({ length: 3 }, (_, i) => new Date().getFullYear() - i)
  return <div className="period-picker">
    <div role="group" aria-label="Date range" className="period-options">{periods.map(option => <button key={option} type="button" aria-pressed={value.period === option} onClick={() => onChange({ ...value, period: option })}>{option}</button>)}</div>
    {(value.period === 'Weekly' || value.period === 'Monthly') && <label>{value.period === 'Weekly' ? 'Date in week' : 'Date in month'}<input type="date" max={today} value={value.reference} onChange={e => onChange({ ...value, reference: e.target.value })} /></label>}
    {value.period === 'Annual' && <label>Year<select value={value.year} onChange={e => onChange({ ...value, year: Number(e.target.value) })}>{years.map(y => <option key={y}>{y}</option>)}</select></label>}
    {value.period === 'Custom' && <><label>From<input type="date" max={today} value={value.custom[0]} onChange={e => onChange({ ...value, custom: [e.target.value, value.custom[1]] })} /></label><label>To<input type="date" max={today} value={value.custom[1]} onChange={e => onChange({ ...value, custom: [value.custom[0], e.target.value] })} /></label></>}
  </div>
}

export const defaultPeriod = (period: Period = 'Monthly') => ({ period, reference: key(new Date()), year: new Date().getFullYear(), custom: [key(shift(new Date(), -29)), key(new Date())] as [string, string] })