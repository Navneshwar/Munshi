import { useState } from 'react'
import { Modal, button, primary } from './ui'

// Where a step's "Show me" button goes; App maps it to its own navigate().
export type TourPlace = 'Home' | 'Talk' | 'Stock' | 'Billing' | 'Requests' | 'Settings' | 'Help'

export const tourSteps: { title: string; text: string; place?: TourPlace; say?: string }[] = [
  { title: 'Welcome to Munshi', text: 'Munshi turns what you say at the counter into stock records, bills and customer callbacks, in Tamil, English or Tanglish. This tour takes about a minute.' },
  { title: 'Talk to Munshi', place: 'Talk', say: 'Godown-la irundhu anju box anchor bolt showcase-ku eduthutu vaa',
    text: 'Tap Talk (or press Shift+Space on a computer) and say one sentence. Munshi reads it back first. Say “sari” or tap Confirm to save it, or “venaam” to cancel. Nothing that changes stock is saved without your OK.' },
  { title: 'Never lose an “illa”', place: 'Requests', say: 'Murugan truck air filter kettaaru, illa.',
    text: 'When a customer asks for something you don’t have, just say so. It is saved at once (with 10 seconds to undo) and shows in Follow-ups. When the item arrives, Munshi tells you who to call back.' },
  { title: 'Stock you can trust', place: 'Stock', say: 'Ravi-kitta irundhu 30 box anchor bolt vandhuchu',
    text: 'Items shows what is in the showcase and the godown. Say when goods arrive, when something runs out (“wood screw theerndhu pochu”), or ask “anchor bolt evlo irukku?”.' },
  { title: 'Bills', place: 'Billing', say: '2 fan belt vithom',
    text: 'Make a bill by voice or on the Billing screen. Completing a bill takes the items out of the showcase stock.' },
  { title: 'Your morning in one screen', place: 'Home', say: 'Innaikku enna order pannanum?',
    text: 'Home shows today’s sales, customers waiting, callbacks ready and what to reorder from each supplier. Send the briefing to your own WhatsApp from there.' },
  { title: 'Make it yours', place: 'Settings',
    text: 'In Settings: your shop profile for bills, shop rules, voice speed and language, and colours. Tap any small “i” for an explanation. Help has more example sentences and answers. You can restart this tour from Help.' },
]

const DONE_KEY = 'munshi.tourDone'
export const tourDone = () => { try { return localStorage.getItem(DONE_KEY) === '1' } catch { return false } }
export const markTourDone = () => { try { localStorage.setItem(DONE_KEY, '1') } catch { /* private mode */ } }

export default function Tutorial({ onClose, onGo }: { onClose: () => void; onGo: (place: TourPlace) => void }) {
  const [index, setIndex] = useState(0)
  const step = tourSteps[index]
  const last = index === tourSteps.length - 1
  const close = () => { markTourDone(); onClose() }
  return <Modal title={`${step.title} (${index + 1} of ${tourSteps.length})`} onClose={close}>
    <div className="px-5 py-5 tour-step">
      <p className="settings-description">{step.text}</p>
      {step.say && <p className="tour-say"><span>Try saying</span>“{step.say}”</p>}
      <div className="tour-dots" aria-hidden="true">{tourSteps.map((_, dot) => <span key={dot} className={dot === index ? 'on' : ''} />)}</div>
      <div className="row-actions tour-actions">
        {index > 0 && <button type="button" className={button} onClick={() => setIndex(index - 1)}>Back</button>}
        {step.place && <button type="button" className={button} onClick={() => onGo(step.place!)}>Show me</button>}
        {last ? <button type="button" className={primary} onClick={close}>Finish</button>
          : <button type="button" className={primary} onClick={() => setIndex(index + 1)}>Next</button>}
        {!last && <button type="button" className="tour-skip" onClick={close}>Skip tour</button>}
      </div>
    </div>
  </Modal>
}
