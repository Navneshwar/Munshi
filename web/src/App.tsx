import { useState } from 'react'
import Talk from './screens/Talk'
import Dashboard from './screens/Dashboard'
import Requests from './screens/Requests'
import Stock from './screens/Stock'
import People from './screens/People'
import Billing from './screens/Billing'
import Settings from './screens/Settings'

type Page = 'Home' | 'Billing' | 'Stock' | 'Requests' | 'People' | 'Settings'
const tabs: { name: Page | 'Talk'; icon: string }[] = [
  { name: 'Home', icon: '⌂' }, { name: 'Talk', icon: '◉' }, { name: 'Billing', icon: '▤' },
  { name: 'Stock', icon: '▥' }, { name: 'Requests', icon: '♡' }, { name: 'People', icon: '♧' }, { name: 'Settings', icon: '⚙' },
]

export default function App() {
  const [active, setActive] = useState<Page>('Home')
  const [talkOpen, setTalkOpen] = useState(false)
  const page = active === 'Home' ? <Dashboard onNavigate={setActive} onTalk={() => setTalkOpen(true)} />
    : active === 'Billing' ? <Billing />
    : active === 'Stock' ? <Stock />
    : active === 'Requests' ? <Requests />
    : active === 'People' ? <People /> : <Settings onBack={() => setActive('Home')} />

  return <main className={`app-shell ${talkOpen ? 'talk-open' : ''}`}>
    <header className="app-header">
      <div className="brand-mark" aria-hidden="true">ம</div>
      <div className="brand-copy"><h1>Munshi</h1><p>Your shop, in your words</p></div>
      <button className="header-talk" onClick={() => setTalkOpen(true)} aria-label="Open Talk with Munshi">Talk to Munshi</button>
      <button className="header-settings" aria-current={active === 'Settings' ? 'page' : undefined} onClick={() => setActive('Settings')}>Settings</button>
    </header>
    <div className="screen-content" key={active}>{page}</div>
    <nav className="bottom-nav" aria-label="Main navigation">{tabs.map(item => { const selected = item.name === 'Talk' ? talkOpen : active === item.name; return <button key={item.name} className={selected ? 'active' : ''} aria-current={selected ? 'page' : undefined} onClick={() => item.name === 'Talk' ? setTalkOpen(true) : setActive(item.name)}><span className="nav-icon" aria-hidden="true">{item.icon}</span><span>{item.name}</span></button> })}</nav>
    <div className="talk-overlay" role="dialog" aria-modal="false" hidden={!talkOpen} aria-label="Talk to Munshi"><div className="overlay-heading"><strong>Talk to Munshi</strong><button onClick={() => setTalkOpen(false)} aria-label="Close Talk">Close</button></div><Talk active={talkOpen} /></div>
  </main>
}
