import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { button, primary } from './ui'

// Screens a step can open; App maps them to its own navigate().
export type TourPlace = 'Home' | 'Talk' | 'Stock' | 'Billing' | 'Requests' | 'Settings' | 'Help'

// target: the menu entry or button to spotlight ([data-tour] in App). open: the screen shown behind the dim.
export const tourSteps: { title: string; text: string; target?: TourPlace; open?: TourPlace; say?: string }[] = [
  { title: 'Welcome to Munshi', text: 'Munshi turns what you say at the counter into stock records, bills and customer callbacks, in Tamil, English or Tanglish. This tour takes about a minute.' },
  { title: 'Talk to Munshi', target: 'Talk', say: 'Godown-la irundhu anju box anchor bolt showcase-ku eduthutu vaa',
    text: 'Tap Talk (or press Shift+Space on a computer) and say one sentence. Munshi reads it back first. Say “sari” or tap Confirm to save it, or “venaam” to cancel. Nothing that changes stock is saved without your OK.' },
  { title: 'Never lose an “illa”', target: 'Requests', open: 'Requests', say: 'Murugan truck air filter kettaaru, illa.',
    text: 'When a customer asks for something you don’t have, just say so. It is saved at once (with 10 seconds to undo) and shows here in Follow-ups. When the item arrives, Munshi tells you who to call back.' },
  { title: 'Stock you can trust', target: 'Stock', open: 'Stock', say: 'Ravi-kitta irundhu 30 box anchor bolt vandhuchu',
    text: 'Items shows what is in the showcase and the godown. Say when goods arrive, when something runs out (“wood screw theerndhu pochu”), or ask “anchor bolt evlo irukku?”.' },
  { title: 'Bills', target: 'Billing', open: 'Billing', say: '2 fan belt vithom',
    text: 'Make a bill by voice or on this screen. Completing a bill takes the items out of the showcase stock.' },
  { title: 'Your morning in one screen', target: 'Home', open: 'Home', say: 'Innaikku enna order pannanum?',
    text: 'Home shows today’s sales, customers waiting, callbacks ready and what to reorder from each supplier. Send the briefing to your own WhatsApp from here.' },
  { title: 'Make it yours', target: 'Settings', open: 'Settings',
    text: 'Settings has your shop profile for bills, shop rules, voice speed and language, and colours. Tap any small “i” for an explanation.' },
  { title: 'Help is always here', target: 'Help',
    text: 'Help has example sentences, answers to common questions and this tour, any time you need it.' },
]

const DONE_KEY = 'munshi.tourDone'
export const tourDone = () => { try { return localStorage.getItem(DONE_KEY) === '1' } catch { return false } }
export const markTourDone = () => { try { localStorage.setItem(DONE_KEY, '1') } catch { /* private mode */ } }

type Box = { top: number; left: number; width: number; height: number }
const PAD = 6 // space between the highlighted element and the edge of the spotlight
const CARD = 340 // card width on wide screens
const GAP = 14

// Card beside the spotlight: to the right when there is room (desktop side menu), else below or above (phone tab strip).
// height: the card's measured height, so it is kept fully on screen.
export function cardPosition(spot: Box | null, height: number, screen = { width: window.innerWidth, height: window.innerHeight }): React.CSSProperties {
  const width = Math.min(CARD, screen.width - 32)
  const fitTop = (top: number) => Math.max(16, Math.min(top, screen.height - height - 16))
  if (!spot) return { width, left: (screen.width - width) / 2, top: fitTop((screen.height - height) / 2) }
  const middle = spot.left + spot.width / 2 - width / 2
  const left = Math.min(Math.max(16, middle), screen.width - width - 16)
  if (screen.width - (spot.left + spot.width) >= width + GAP + 16) return { width, left: spot.left + spot.width + GAP, top: fitTop(spot.top - 8) }
  const below = spot.top + spot.height + GAP
  if (below + height <= screen.height - 16) return { width, left, top: below }
  return { width, left, top: fitTop(spot.top - GAP - height) }
}

export default function Tutorial({ onClose, onGo }: { onClose: () => void; onGo: (place: TourPlace) => void }) {
  const [index, setIndex] = useState(0)
  const [spot, setSpot] = useState<Box | null>(null)
  const next = useRef<HTMLButtonElement>(null)
  const card = useRef<HTMLElement>(null)
  const [cardHeight, setCardHeight] = useState(320)
  useLayoutEffect(() => { const height = card.current?.offsetHeight; if (height && height !== cardHeight) setCardHeight(height) })
  const step = tourSteps[index]
  const last = index === tourSteps.length - 1
  const close = () => { markTourDone(); onClose() }

  useEffect(() => { if (step.open) onGo(step.open) }, [index])

  // Follow the target as the page changes, scrolls or resizes (the phone tab strip scrolls sideways).
  useLayoutEffect(() => {
    const target = step.target && document.querySelector<HTMLElement>(`[data-tour="${step.target}"]`)
    target?.scrollIntoView?.({ block: 'nearest', inline: 'center' })
    const measure = () => {
      const rect = target?.getBoundingClientRect()
      setSpot(rect && rect.width > 0 ? { top: rect.top - PAD, left: rect.left - PAD, width: rect.width + PAD * 2, height: rect.height + PAD * 2 } : null)
    }
    measure()
    const timer = window.setTimeout(measure, 250) // after the new screen has rendered
    window.addEventListener('resize', measure)
    window.addEventListener('scroll', measure, true)
    next.current?.focus()
    return () => { window.clearTimeout(timer); window.removeEventListener('resize', measure); window.removeEventListener('scroll', measure, true) }
  }, [index])

  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if (event.key === 'Escape') close()
      if (event.key === 'ArrowRight' && !last) setIndex(index + 1)
      if (event.key === 'ArrowLeft' && index > 0) setIndex(index - 1)
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [index])

  return <div className="tour-layer">
    {/* The page stays visible but cannot be clicked during the tour; only the spotlight is bright. */}
    <div className={spot ? 'tour-blocker' : 'tour-blocker dim'} aria-hidden="true" />
    {spot && <div className="tour-spot" aria-hidden="true" style={spot} />}
    <section ref={card} className="tour-card" role="dialog" aria-modal="false" aria-labelledby="tour-title" style={cardPosition(spot, cardHeight)}>
      <p className="tour-count">Step {index + 1} of {tourSteps.length}</p>
      <h2 id="tour-title">{step.title}</h2>
      <p className="settings-description">{step.text}</p>
      {step.say && <p className="tour-say"><span>Try saying</span>“{step.say}”</p>}
      <div className="tour-dots" aria-hidden="true">{tourSteps.map((_, dot) => <span key={dot} className={dot === index ? 'on' : ''} />)}</div>
      <div className="tour-actions">
        {index > 0 && <button type="button" className={button} onClick={() => setIndex(index - 1)}>Back</button>}
        {last ? <button ref={next} type="button" className={primary} onClick={close}>Finish</button>
          : <button ref={next} type="button" className={primary} onClick={() => setIndex(index + 1)}>Next</button>}
        {!last && <button type="button" className="tour-skip" onClick={close}>Skip tour</button>}
      </div>
    </section>
  </div>
}
