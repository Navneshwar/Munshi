import type { CSSProperties } from 'react'
import './landing.css'

// First screen for signed-out visitors when login is on. Pure presentation: every button hands over to the sign-in form.

// The hero loops through these three counter moments on one shared 12 s clock (4 s each), so the orb,
// the spoken words and the saved record always move together.
const SCENES = [
  { said: 'Anchor bolt 10 mm illa.', lang: 'ta', title: 'Turned-away request saved', detail: 'Munshi reminds you when it arrives, so the sale comes back.' },
  { said: 'Ravi-kitta irundhu 30 box vandhuchu', lang: 'ta', title: '30 boxes added to the godown', detail: '2 waiting customers moved to today\'s callback list.' },
  { said: 'GI clamp evlo irukku?', lang: 'ta', title: 'Showcase 4, godown 10, total 14', detail: 'Read from your own stock, never guessed.' },
]

const STEPS = [
  { title: 'Say it', text: 'Hold the mic and speak one sentence, the way you would tell your assistant.' },
  { title: 'Hear it back', text: 'Anything that changes stock or money is read back first: "5 elbow showcase-ku maathava?"' },
  { title: 'Say sari', text: 'Munshi saves it. A turned-away request is saved at once, with a 10-second Undo.' },
]

const FEATURES = [
  { title: 'Showcase and godown', text: 'Stock is counted in both places, and every move between them is recorded.' },
  { title: 'Look-alike sizes', text: 'When 3/4 inch and 1 inch both match, Munshi asks "Edhu?" instead of picking one.' },
  { title: 'Supplier orders on WhatsApp', text: 'One reorder list per supplier, ready to send from your own WhatsApp.' },
  { title: 'Callbacks', text: 'When a requested item arrives, the customers who asked for it are listed with their numbers.' },
  { title: 'Bills and udhaar', text: 'Voice bills reduce stock. Customer balances come from posted bills and recorded payments.' },
  { title: 'On the phone you already have', text: 'Munshi opens in the browser on an Android phone. There is no app to install.' },
]

const SHOPS = ['Hardware', 'Plumbing', 'Electrical', 'Truck spare parts']

const FAQ = [
  { q: 'Do I have to type anything?', a: 'No. Stock moves, sales, receiving goods and turned-away requests each take one spoken sentence. Typing is there for when the shop is too noisy.' },
  { q: 'Which languages does it understand?', a: 'Tamil, English and Tanglish, including Tamil numbers and fractions such as kaal, arai and mukkal.' },
  { q: 'Can it change my stock by mistake?', a: 'Nothing that changes stock or money is saved until you confirm the read-back.' },
  { q: 'Will it message my customers on its own?', a: 'No. Munshi drafts the WhatsApp message; you choose whether to send it.' },
  { q: 'What if the AI service is busy?', a: 'Common sentences, such as stock questions, still work through Munshi\'s built-in rules.' },
]

const Mic = () => <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></svg>

export default function Landing({ onSignIn, onCreate }: { onSignIn: () => void; onCreate: () => void }) {
  return <main className="landing">
    <header className="landing-bar">
      <span className="landing-brand"><img src="/logo.png" alt="" /><span>Munshi</span></span>
      <button className="landing-signin" onClick={onSignIn}>Sign in</button>
    </header>

    <section className="landing-hero">
      <div className="landing-copy">
        <h1>Say it at the counter. Munshi writes it down.</h1>
        <p className="landing-lead">Stock, bills, supplier orders and customer callbacks for small hardware and spare-parts shops. Speak in Tamil, English or Tanglish; your hands stay free for the customer.</p>
        <div className="landing-actions">
          <button className="landing-primary" onClick={onCreate}>Create a free account</button>
          <button className="landing-secondary" onClick={onSignIn}>I already have an account</button>
        </div>
      </div>

      <figure className="landing-stage" aria-label="Examples of what a shop owner says and what Munshi saves">
        <img className="landing-photo" src="/landing/shop-counter.webp" alt="A shop owner at his hardware counter speaking into his phone, with shelves of pipe fittings behind him" width="1536" height="1024" />
        <div className="landing-voice">
          <div className="landing-orb" aria-hidden="true"><i /><i /><i /><Mic /></div>
          <div className="landing-scenes">
            {SCENES.map((scene, index) => <div className="landing-scene" key={scene.said} style={{ '--i': index } as CSSProperties}>
              <p className="landing-said" lang={scene.lang}>"{scene.said}"</p>
              <div className="landing-record"><strong>{scene.title}</strong><span>{scene.detail}</span></div>
            </div>)}
          </div>
        </div>
      </figure>
    </section>

    <section className="landing-band landing-steps" aria-labelledby="landing-steps-title">
      <h2 id="landing-steps-title">From a sentence to a saved record</h2>
      <ol>
        {STEPS.map((step, index) => <li key={step.title}><span className="landing-step-number" aria-hidden="true">{index + 1}</span><h3>{step.title}</h3><p>{step.text}</p></li>)}
      </ol>
    </section>

    <section className="landing-band" aria-labelledby="landing-features-title">
      <h2 id="landing-features-title">What Munshi keeps track of</h2>
      <ul className="landing-features">
        {FEATURES.map(feature => <li key={feature.title}><h3>{feature.title}</h3><p>{feature.text}</p></li>)}
      </ul>
    </section>

    <section className="landing-band landing-money">
      <img src="/landing/shelves-illustration.webp" alt="Shop shelves with one empty gap marked by a rupee price tag" width="1536" height="1024" loading="lazy" />
      <div>
        <h2>Every "illa" has a rupee value</h2>
        <p>Munshi records each item a customer asked for and you did not have. It shows the value turned away, which customers to call back when stock arrives, and what to reorder from which supplier.</p>
      </div>
    </section>

    <section className="landing-band landing-shops" aria-labelledby="landing-shops-title">
      <h2 id="landing-shops-title">Made for one- to three-person shops</h2>
      <ul>{SHOPS.map(shop => <li key={shop}>{shop}</li>)}</ul>
      <p>Shops with 300 to 3,000 items, kept today in a paper register or in the owner's head.</p>
    </section>

    <section className="landing-band landing-faq" aria-labelledby="landing-faq-title">
      <h2 id="landing-faq-title">Questions shop owners ask</h2>
      {FAQ.map(item => <details key={item.q}><summary>{item.q}</summary><p>{item.a}</p></details>)}
    </section>

    <section className="landing-end">
      <h2>Start with the catalogue you already have</h2>
      <p>Import your items from a CSV file, then talk to Munshi from your phone at the counter.</p>
      <button className="landing-primary" onClick={onCreate}>Create a free account</button>
    </section>

    <footer className="landing-footer">
      <span>Munshi, the voice shop assistant</span>
      <button className="landing-link" onClick={onSignIn}>Sign in</button>
    </footer>
  </main>
}
