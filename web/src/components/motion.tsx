import { useEffect, useRef, useState } from 'react'

// No matchMedia (tests) counts as "no motion", so figures are shown at once there.
const reducedMotion = () => typeof window.matchMedia !== 'function' || window.matchMedia('(prefers-reduced-motion: reduce)').matches

// Counts up to `value`: from 0 the first time, from the figure on screen after that. Shows `value` at once when motion is reduced.
export function useCountUp(value: number, ms = 800) {
  const [shown, setShown] = useState(() => (reducedMotion() ? value : 0))
  const current = useRef(shown)
  useEffect(() => {
    if (reducedMotion()) { current.current = value; setShown(value); return }
    const from = current.current
    const began = performance.now()
    let frame = 0
    const tick = (now: number) => {
      const t = Math.min(1, (now - began) / ms)
      current.current = t === 1 ? value : from + (value - from) * (1 - (1 - t) ** 3)
      setShown(current.current)
      if (t < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [value, ms])
  return shown
}

// A rupee figure that tallies up. Screen readers get the final figure once, not every step.
export function Tally({ value, format }: { value: number; format: (value: number) => string }) {
  const shown = useCountUp(value)
  if (shown === value) return <>{format(value)}</>
  return <><span aria-hidden="true">{format(shown)}</span><span className="sr-only">{format(value)}</span></>
}
