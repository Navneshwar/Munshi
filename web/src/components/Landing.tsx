// First screen for signed-out visitors when login is on. Pure presentation: both buttons hand over to the sign-in form.
const EXAMPLES = [
  { said: 'Ravi-kitta irundhu 30 box anchor bolt vandhuchu', did: 'Adds 30 boxes to the godown and moves waiting customers to the callback list.' },
  { said: 'GI clamp evlo irukku?', did: 'Showcase 4, godown 10, total 14. Read from your own stock, never guessed.' },
  { said: 'கோடவுன்ல இருந்து 5 elbow showcase-க்கு', did: 'Reads it back first: move 5 elbows to the showcase? Nothing changes until you say sari.' },
]

export default function Landing({ onSignIn, onCreate }: { onSignIn: () => void; onCreate: () => void }) {
  return <main className="landing">
    <header className="landing-bar">
      <span className="landing-brand"><img src="/logo.png" alt="" /><span>Munshi</span></span>
      <button className="landing-signin" onClick={onSignIn}>Sign in</button>
    </header>

    <section className="landing-hero">
      <div className="landing-copy">
        <h1>Say it at the counter. Munshi writes it down.</h1>
        <p className="landing-lead">Stock, bills, supplier orders and customer callbacks for hardware and spare-parts shops. Speak in Tamil, English or Tanglish; no typing.</p>
        <div className="landing-actions">
          <button className="landing-primary" onClick={onCreate}>Create a free account</button>
          <button className="landing-secondary" onClick={onSignIn}>I already have an account</button>
        </div>
      </div>

      <div className="landing-demo" aria-label="Example: the owner says a customer was turned away and Munshi saves it">
        <div className="landing-orb" aria-hidden="true"><i /><i /><i />
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></svg>
        </div>
        <p className="landing-said" lang="ta">"Anchor bolt 10 mm illa."</p>
        <div className="landing-record">
          <strong>Turned-away request saved</strong>
          <span>Anchor bolt 10 mm · 1 customer waiting</span>
          <span>Munshi reminds you when it arrives, so the sale comes back.</span>
        </div>
      </div>
    </section>

    <section className="landing-examples" aria-labelledby="landing-examples-title">
      <h2 id="landing-examples-title">What you say, and what Munshi does</h2>
      <ul>
        {EXAMPLES.map(example => <li key={example.said}>
          <p className="landing-quote" lang="ta">{example.said}</p>
          <p>{example.did}</p>
        </li>)}
      </ul>
    </section>

    <section className="landing-money">
      <svg className="landing-shelf" viewBox="0 0 320 120" aria-hidden="true">
        <path d="M10 40h300M10 100h300" stroke="#21563d" strokeWidth="4" strokeLinecap="round" />
        <g fill="#9fcfb0"><rect x="30" y="14" width="34" height="26" rx="4" /><rect x="72" y="20" width="26" height="20" rx="4" /><circle cx="130" cy="28" r="12" /><rect x="156" y="10" width="14" height="30" rx="3" /><rect x="176" y="10" width="14" height="30" rx="3" /></g>
        <g fill="#21563d"><rect x="40" y="70" width="60" height="30" rx="4" /><circle cx="140" cy="86" r="14" /><rect x="176" y="62" width="22" height="38" rx="4" /><rect x="214" y="74" width="40" height="26" rx="4" /></g>
        <rect x="226" y="12" width="52" height="28" rx="6" fill="#f4b942" /><text x="252" y="31" textAnchor="middle" fontSize="15" fontWeight="700" fill="#1c2922">₹</text>
      </svg>
      <div>
        <h2>Every "illa" has a rupee value</h2>
        <p>Munshi records each item a customer asked for and you did not have. It shows the value turned away, which customers to call back when stock arrives, and what to reorder from which supplier.</p>
      </div>
    </section>

    <section className="landing-end">
      <h2>Start with the catalogue you already have</h2>
      <p>Import your items from a CSV file, then talk to Munshi from your phone at the counter.</p>
      <button className="landing-primary" onClick={onCreate}>Create a free account</button>
    </section>
  </main>
}
