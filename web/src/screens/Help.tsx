import { useState } from 'react'

// Sentences from the parser's regression set (api/tests/sentences.csv) and CLAUDE.md, so every example works.
const examples: { topic: string; lines: string[] }[] = [
  { topic: 'Switch screens by voice', lines: ['Open billing', 'Show inventory', 'Go to dashboard', 'Settings open pannu', 'பில்லிங் திற'] },
  { topic: 'Customer turned away', lines: ['Murugan truck air filter kettaaru, illa.', 'Senthil mukkal inch CPVC elbow kettaaru illa'] },
  { topic: 'Move stock', lines: ['Godown-la irundhu anju box anchor bolt showcase-ku eduthutu vaa', 'Moonu box 10 mm anchor bolt showcase-ku kondu vaa'] },
  { topic: 'Ran out', lines: ['Mukkal inch CPVC elbow theernduchu', 'Wood screw theerndhu pochu'] },
  { topic: 'Goods arrived', lines: ['Ravi-kitta irundhu 30 box anchor bolt vandhuchu'] },
  { topic: 'Sales', lines: ['2 fan belt vithom'] },
  { topic: 'Questions', lines: ['Anchor bolt evlo irukku?', 'Arai inch CPVC tee irukka?', 'Innaikku enna order pannanum?'] },
  { topic: 'Fixing a mistake', lines: ['Thappu, moonu box', 'Venaam', 'Idha marandhidu'] },
]

const faqs: { q: string; a: string }[] = [
  { q: 'Can I switch tabs with my voice?', a: 'Yes. Open Talk with Munshi, tap the microphone (or press Shift + Space), and say “Open billing”, “Show inventory”, or “Go to dashboard”. English, Tamil and Tanglish navigation commands work. Confirm or cancel any pending transaction before switching. The microphone stops when you leave Talk; use the shortcut to speak again from another screen.' },
  { q: 'Munshi did not understand me. What should I do?', a: 'Say one full sentence, close to the phone. If Munshi still cannot hear you twice in a row, typing opens by itself. Use Settings → Voice on this phone → Test the microphone to see exactly what Munshi hears.' },
  { q: 'Do I have to speak Tamil?', a: 'No. Tamil, English and Tanglish all work, even mixed in one sentence. You never need to switch language.' },
  { q: 'I said the wrong number. How do I fix it?', a: 'Before you confirm, say “thappu, moonu box” to change only the quantity, or “venaam” to cancel. Nothing that changes stock is saved until you say “sari” or tap Confirm.' },
  { q: 'Munshi asks “Edhu?”. Why?', a: 'Two items sound alike (for example 3/4 inch and 1 inch). Pick the right one; Munshi never swaps a size on its own, and it learns your word for that item.' },
  { q: 'How do I undo a turned-away request?', a: 'Tap Undo within 10 seconds, or say “idha marandhidu”. Turned-away requests never change stock.' },
  { q: 'When does Munshi tell me to reorder?', a: 'When showcase + godown stock falls to the item’s reorder level (or the shop default in Settings → Shop rules). It suggests enough to reach twice that level, grouped by supplier, with a WhatsApp message ready to send.' },
  { q: 'How do I load all my items?', a: 'Settings → Your data → Import catalogue, with a CSV or Excel file. You see a preview before anything is saved. To try Munshi first, use Settings → Demo shop.' },
  { q: 'How do I keep a copy of my data?', a: 'Settings → Your data → Download Excel gives you everything in one file: items, customers, suppliers, stock, bills, purchases, payments and requests.' },
  { q: 'Can my counter assistant use Munshi?', a: 'When sign-in is turned on, invite them by email in Settings → Account. Staff can record and make bills, but cannot change shop settings.' },
  { q: 'Will Munshi message my customers by itself?', a: 'Never. Munshi prepares the WhatsApp message; you open and send it. Save a customer’s number only when they agree, and tick “Customer agreed” in People.' },
  { q: 'What are the small “i” icons?', a: 'Hover over them with a mouse, or tap them on a phone, for a short explanation of that number or setting.' },
]

const REPORT_URL = 'https://github.com/Navneshwar/Munshi/issues/new'

export default function Help({ onStartTour, onBack }: { onStartTour: () => void; onBack: () => void }) {
  const [query, setQuery] = useState('')
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const matches = (text: string) => words.every(word => text.toLowerCase().includes(word))
  const shownFaqs = faqs.filter(item => matches(`${item.q} ${item.a}`))
  const shownExamples = examples.map(group => ({ ...group, lines: group.lines.filter(line => matches(`${group.topic} ${line}`)) })).filter(group => group.lines.length)

  return <section className="data-screen help-screen">
    <div className="screen-heading"><div><span className="eyebrow">HELP DESK</span><h2>Help</h2></div><button className="refresh" onClick={onBack}>Back to shop</button></div>

    <section className="data-section help-tour"><h3>New to Munshi?</h3>
      <p className="settings-description">A one-minute tour of the main screens, with a sentence to try on each.</p>
      <button className="primary-action" onClick={onStartTour}>Start the tour</button>
    </section>

    <form className="stock-search" role="search" onSubmit={event => event.preventDefault()}>
      <input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Search help, e.g. undo, reorder, Tamil" aria-label="Search help" />
    </form>

    {shownExamples.length > 0 && <section className="data-section"><h3>Things you can say</h3>
      <div className="help-examples">{shownExamples.map(group => <div className="data-row" key={group.topic}><strong>{group.topic}</strong>{group.lines.map(line => <span key={line}>“{line}”</span>)}</div>)}</div>
    </section>}

    {shownFaqs.length > 0 && <section className="data-section"><h3>Questions and answers</h3>
      {shownFaqs.map(item => <details className="help-faq" key={item.q}><summary>{item.q}</summary><p className="settings-description">{item.a}</p></details>)}
    </section>}

    {!shownFaqs.length && !shownExamples.length && <p className="empty-card">No help matches “{query.trim()}”. Try another word, or report it below.</p>}

    <section className="data-section"><h3>Still stuck?</h3>
      <p className="settings-description">Tell the Munshi team what happened and what you said. Please do not include customer phone numbers.</p>
      <a className="primary-action help-report" href={REPORT_URL} target="_blank" rel="noreferrer">Report a problem</a>
    </section>
  </section>
}
